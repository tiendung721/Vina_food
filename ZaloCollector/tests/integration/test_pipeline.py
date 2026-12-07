import copy,json,os,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
import httpx,pytest
from dotenv import dotenv_values
from shared.models import Snapshot,payload_from_raw
from scripts.seed_demo import fixture
from collector_windows.agent.config import Config
from collector_windows.agent.database import connect
from collector_windows.agent.spool import process_file
from collector_windows.agent.uploader import sync_once
from collector_windows.agent.pad import atomic
from collector_windows.agent.heartbeat import send

pytestmark=[pytest.mark.integration,pytest.mark.skipif(os.getenv("VINAFOOD_RUN_INTEGRATION")!="1",reason="Set VINAFOOD_RUN_INTEGRATION=1 with local Docker running")]
ROOT=Path(__file__).resolve().parents[2]

@pytest.fixture(scope="module")
def env():
    values=dotenv_values(ROOT/".env")
    assert values.get("APP_ENV")=="development","Integration tests require development configuration"
    return values

@pytest.fixture(scope="module")
def client(env):
    with httpx.Client(base_url=env["APP_BASE_URL"],timeout=20) as c:
        response=c.post("/api/v1/auth/login",json={"username":env["ADMIN_USERNAME"],"password":env["ADMIN_BOOTSTRAP_PASSWORD"]})
        assert response.status_code==200
        c.headers["X-CSRF-Token"]=response.json()["csrf_token"]
        yield c
        c.post("/api/v1/auth/logout")

def payload(run=None):
    data=fixture(run);snap=Snapshot.model_validate(data)
    items=[]
    for raw in data["messages"]:
        m=payload_from_raw(snap,raw);m.event_id=uuid4();items.append(m.model_dump(mode="json"))
    return {"schema_version":1,"collector_id":"vinafood-win-01","batch_id":str(uuid4()),"messages":items}

def post_batch(env,body):
    return httpx.post(env["APP_BASE_URL"]+"/api/v1/collector/messages/batch",json=body,
        headers={"Authorization":"Bearer "+env["VINAFOOD_COLLECTOR_TOKEN"]},timeout=20)

def test_anonymous_blocked(env):
    for path in ("/api/v1/messages","/api/v1/messages/export","/api/v1/collectors"):
        assert httpx.get(env["APP_BASE_URL"]+path).status_code==401

def test_bad_collector_token(env):
    response=httpx.post(env["APP_BASE_URL"]+"/api/v1/collector/messages/batch",json=payload(),
                        headers={"Authorization":"Bearer invalid"})
    assert response.status_code==401

def test_ingest_duplicate_content_change_and_scope(env,client):
    body=payload()
    first=post_batch(env,body).json()["results"]
    assert all(r["status"]=="accepted" for r in first)
    second=post_batch(env,body).json()["results"]
    assert all(r["status"]=="duplicate" for r in second)
    assert [r["server_message_id"] for r in first]==[r["server_message_id"] for r in second]
    changed=copy.deepcopy(body);changed["messages"][0]["content_raw"]="Changed original"
    assert post_batch(env,changed).json()["results"][0]["error_code"]=="CONTENT_CHANGED"
    wrong=payload();wrong["messages"][0]["group_id"]="outside_allowlist"
    assert post_batch(env,wrong).json()["results"][0]["error_code"]=="GROUP_NOT_ALLOWED"
    stored=client.get("/api/v1/messages/"+first[0]["server_message_id"]).json()
    assert stored["content_raw"]==body["messages"][0]["content_raw"]
    assert "classification" not in stored and "processing" not in stored and "qid" not in stored

def test_partial_valid_invalid(env):
    body=payload();body["messages"][1]["unexpected"]=True;body["messages"][2]["content_raw"]=""
    result=post_batch(env,body).json()["results"]
    assert [r["status"] for r in result]==["accepted","rejected","rejected"]

def test_concurrent_retries(env):
    body=payload()
    with ThreadPoolExecutor(max_workers=5) as pool:
        responses=list(pool.map(lambda _:post_batch(env,body).json()["results"],range(5)))
    for index in range(3):
        assert sum(r[index]["status"]=="accepted" for r in responses)==1
        assert len({r[index]["server_message_id"] for r in responses})==1

def test_search_stats_export_and_no_html_execution_api(env,client):
    marker="synthetic-search-"+str(uuid4())
    body=payload();body["messages"][0]["content_raw"]=marker+" Tiếng Việt có dấu\n<script>test</script>"
    post_batch(env,body)
    params={"q":marker,"group_id":"pws_demo","time_field":"received_at"}
    rows=client.get("/api/v1/messages",params=params).json()
    assert rows["total"]==1
    overview=client.get("/api/v1/statistics/overview",params=params)
    assert overview.status_code==200 and overview.json()["total"]==1
    timeline=client.get("/api/v1/statistics/timeline",params=params)
    assert timeline.status_code==200 and sum(x["count"] for x in timeline.json()["items"])==1
    exported=client.get("/api/v1/messages/export",params=params)
    assert exported.status_code==200
    assert json.loads(exported.text.strip())["content_raw"]==body["messages"][0]["content_raw"]
    assert client.get("/api/v1/messages",params={"q":"[","sort":"$where"}).status_code==422
    assert client.get("/api/v1/messages",params={"q":marker+" Tiếng Việt"}).json()["total"]==1
    assert client.get("/api/v1/messages",params={"q":marker,"date_from":"2099-01-01T00:00:00Z"}).json()["total"]==0

def test_csrf_and_origin(env,client):
    groups=client.get("/api/v1/groups").json()["items"];gid=groups[0]["group_id"]
    response=client.patch("/api/v1/groups/"+gid,json={"enabled":True},headers={"X-CSRF-Token":""})
    assert response.status_code==403
    response=client.patch("/api/v1/groups/"+gid,json={"enabled":True},headers={"Origin":"https://untrusted.example"})
    assert response.status_code==403

def test_body_size(env):
    response=httpx.post(env["APP_BASE_URL"]+"/api/v1/collector/messages/batch",content=b"x"*(2*1024*1024+1))
    assert response.status_code==413

def test_spool_to_dashboard_and_agent_not_fake_healthy(env,client,tmp_path,monkeypatch):
    c=Config(root_dir=str(tmp_path),api_base_url=env["APP_BASE_URL"])
    c.folders();monkeypatch.setenv(c.collector_token_env,env["VINAFOOD_COLLECTOR_TOKEN"])
    db=connect(c.root);data=fixture()
    p=c.root/"data/spool/scan_e2e.json";atomic(p,data)
    assert process_file(db,c,p)["accepted"]==3
    assert sync_once(db,c)["sent"]==3
    ids=[r[0] for r in db.execute("SELECT server_message_id FROM outbox")]
    assert len(ids)==3
    for mid in ids:assert client.get("/api/v1/messages/"+mid).status_code==200
    atomic(c.root/"data/collector_health.json",{"state":"STOPPED","group_verified":False,"last_scan_at":None})
    assert send(db,c).get("ok")
    collector=client.get("/api/v1/collectors").json()["items"][0]
    assert collector["status"]=="DEGRADED"
    assert "token_hash" not in collector
    atomic(c.root/"data/collector_health.json",{"state":"RUNNING","group_verified":True,"last_scan_at":__import__("shared.models",fromlist=["iso"]).iso()})
    send(db,c)
    assert client.get("/api/v1/collectors").json()["items"][0]["status"]=="HEALTHY"
    # Report the actual test ending condition: PAD is not running on the real machine.
    atomic(c.root/"data/collector_health.json",{"state":"STOPPED","group_verified":False,"last_scan_at":None})
    send(db,c);db.close()

def test_concurrent_conflicting_alias_enrichment(env):
    body=payload();body["messages"]=body["messages"][:1];body["messages"][0]["qid_hash"]=None
    body["messages"][0]["identity_quality"]="candidate_frame"
    assert post_batch(env,body).json()["results"][0]["status"]=="accepted"
    requests=[]
    for _ in range(5):
        contender=copy.deepcopy(body);contender["messages"][0]["event_id"]=str(uuid4())
        contender["messages"][0]["qid_hash"]=__import__("hashlib").sha256(str(uuid4()).encode()).hexdigest()
        contender["messages"][0]["identity_quality"]="candidate_qid";requests.append(contender)
    with ThreadPoolExecutor(max_workers=5) as pool:
        responses=list(pool.map(lambda b:post_batch(env,b).json()["results"][0],requests))
    assert sum(r["status"]=="duplicate" for r in responses)==1
    assert sum(r["error_code"]=="IDENTITY_CONFLICT" for r in responses)==4


def test_rescan_updates_last_collection_without_replacing_the_message(env,client,tmp_path,monkeypatch):
    from datetime import timedelta
    from shared.models import utcnow,iso
    c=Config(root_dir=str(tmp_path),api_base_url=env['APP_BASE_URL'])
    c.folders();monkeypatch.setenv(c.collector_token_env,env['VINAFOOD_COLLECTOR_TOKEN'])
    data=fixture();data['messages']=data['messages'][:1]
    marker='synthetic-rescan-'+str(uuid4())
    data['messages'][0]['content_raw']='[DỮ LIỆU GIẢ LẬP] '+marker
    original_time=utcnow().replace(microsecond=0)-timedelta(hours=1)
    data['collected_at']=iso(original_time)
    db=connect(c.root)
    try:
        path=c.root/'data/spool/first.json';atomic(path,data);process_file(db,c,path)
        original_payload=json.loads(db.execute('SELECT payload_json FROM messages').fetchone()[0])
        assert sync_once(db,c)['sent']==1
        mid=db.execute('SELECT server_message_id FROM outbox').fetchone()[0]
        first=client.get('/api/v1/messages/'+mid).json()
        update=copy.deepcopy(data);update['sequence']=2
        update['collected_at']=iso(original_time+timedelta(minutes=30))
        path=c.root/'data/spool/rescan.json';atomic(path,update)
        assert process_file(db,c,path)['duplicate']==1
        assert sync_once(db,c)['sent']==1
        assert db.execute('SELECT server_message_id FROM outbox').fetchone()[0]==mid
        stored=client.get('/api/v1/messages/'+mid).json()
        assert stored['received_at']==first['received_at']
        assert stored['collected_at']==first['collected_at']
        assert stored['last_collected_at']!=first['last_collected_at']
        assert stored['content_raw']==first['content_raw']
        rows=client.get('/api/v1/messages',params={'q':marker,'time_field':'last_collected_at',
            'date_from':update['collected_at'],'sort':'-last_collected_at'}).json()
        assert rows['total']==1 and rows['items'][0]['id']==mid
        # Delayed retries must not overwrite the newer observation on the server.
        body={'schema_version':1,'collector_id':c.collector_id,'batch_id':str(uuid4()),'messages':[original_payload]}
        assert post_batch(env,body).json()['results'][0]['status']=='duplicate'
        assert client.get('/api/v1/messages/'+mid).json()['last_collected_at']==stored['last_collected_at']
    finally:db.close()
