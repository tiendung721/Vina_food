import json,shutil,time
import httpx,pytest
from .conftest import raw,snapshot,write
from agent.spool import process_file,ingest_once
from agent.uploader import sync_once
from agent.outbox import claim

def test_replay_ten_times_one_event(db,config):
    data=snapshot()
    for n in range(10):process_file(db,config,write(config,data,f"scan{n}.json"))
    assert db.execute("SELECT count(*) FROM messages").fetchone()[0]==1
    assert db.execute("SELECT count(*) FROM outbox").fetchone()[0]==1

def test_identical_text_different_ids(db,config):
    data=snapshot([raw(),raw("message-frame_1795681800000_suffix","SYNTHETIC_QID_2")])
    process_file(db,config,write(config,data))
    assert db.execute("SELECT count(*) FROM messages").fetchone()[0]==2

def test_alias_conflict_keeps_raw(db,config):
    a,b=raw(),raw("message-frame_1795681800001","SYNTHETIC_QID_2")
    process_file(db,config,write(config,snapshot([a,b])))
    conflict=raw(b["frame_id"],a["qid"])
    process_file(db,config,write(config,snapshot([conflict],2),"conflict.json"))
    assert db.execute("SELECT reason FROM diagnostic_items").fetchone()[0]=="IDENTITY_CONFLICT"
    assert list((config.root/"data/quarantine").glob("*.json"))
    assert db.execute("SELECT count(*) FROM messages").fetchone()[0]==2

def test_changed_content_preserves_original(db,config):
    process_file(db,config,write(config,snapshot()))
    process_file(db,config,write(config,snapshot([raw(text="Đã đổi nội dung")],2),"changed.json"))
    assert db.execute("SELECT reason FROM diagnostic_items").fetchone()[0]=="CONTENT_CHANGED"
    assert json.loads(db.execute("SELECT payload_json FROM messages").fetchone()[0])["content_raw"]==raw()["content_raw"]

def test_bom_tmp_malformed_partial(db,config):
    (config.root/"data/spool/unready.tmp").write_text("{",encoding="utf-8")
    (config.root/"data/spool/broken.json").write_text("{",encoding="utf-8")
    write(config,snapshot([raw(),raw(qid=None,frame=None)]),"mixed.json",True)
    result=ingest_once(db,config)
    assert result["accepted"]==1 and result["diagnostics"]==2
    assert (config.root/"data/spool/unready.tmp").exists()

def test_crash_after_commit_replays(db,config,monkeypatch):
    import agent.spool as spool
    path=write(config,snapshot())
    real=spool.os.replace
    monkeypatch.setattr(spool.os,"replace",lambda *a:(_ for _ in ()).throw(OSError("simulated file lock")))
    with pytest.raises(OSError):process_file(db,config,path)
    assert db.execute("SELECT count(*) FROM messages").fetchone()[0]==1
    monkeypatch.setattr(spool.os,"replace",real)
    process_file(db,config,path)
    assert db.execute("SELECT count(*) FROM messages").fetchone()[0]==1

def test_restart_recovers_expired_lease(db,config):
    process_file(db,config,write(config,snapshot()))
    first=claim(db)[0]["event_id"]
    assert claim(db)==[]
    db.execute("UPDATE outbox SET lease_until=?",(time.time()-1,))
    assert claim(db)[0]["event_id"]==first

def test_partial_ack_only_one_item(db,config):
    process_file(db,config,write(config,snapshot([raw(),raw("message-frame_1795681800001","SYNTHETIC_QID_2")])))
    def response(req):
        body=json.loads(req.content)
        return httpx.Response(200,json={"schema_version":1,"batch_id":body["batch_id"],"results":[{
            "item_index":0,"event_id":body["messages"][0]["event_id"],"status":"accepted",
            "server_message_id":"server-one","retryable":False}]})
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        assert sync_once(db,config,client)["sent"]==1
    assert dict(db.execute("SELECT status,count(*) FROM outbox GROUP BY status").fetchall())=={"ACKED":1,"RETRY":1}

@pytest.mark.parametrize("status,expected",[(401,"RETRY"),(429,"RETRY"),(503,"RETRY"),(413,"DEAD_LETTER")])
def test_http_failures_keep_data(db,config,status,expected):
    process_file(db,config,write(config,snapshot()))
    with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(status,headers={"Retry-After":"120"}))) as client:
        sync_once(db,config,client)
    row=db.execute("SELECT status,next_retry_at FROM outbox").fetchone()
    assert row["status"]==expected and db.execute("SELECT count(*) FROM messages").fetchone()[0]==1

def test_ack_lost_retries_same_uuid(db,config):
    process_file(db,config,write(config,snapshot()))
    captured=[]
    def transport(req):
        body=json.loads(req.content);captured.append(body["messages"][0]["event_id"])
        if len(captured)==1:raise httpx.ReadTimeout("ACK lost")
        return httpx.Response(200,json={"schema_version":1,"batch_id":body["batch_id"],"results":[{
            "item_index":0,"event_id":captured[-1],"status":"duplicate","server_message_id":"same-server",
            "retryable":False}]})
    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        sync_once(db,config,client);db.execute("UPDATE outbox SET next_retry_at=0");sync_once(db,config,client)
    assert captured[0]==captured[1]
    assert db.execute("SELECT status FROM outbox").fetchone()[0]=="ACKED"

def test_conflicting_ack_is_not_accepted(db,config):
    process_file(db,config,write(config,snapshot()))
    def handler(req):
        body=json.loads(req.content)
        item={"item_index":0,"event_id":body["messages"][0]["event_id"],"status":"accepted","server_message_id":"one"}
        return httpx.Response(200,json={"schema_version":1,"batch_id":body["batch_id"],"results":[item,item]})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:sync_once(db,config,client)
    assert db.execute("SELECT status FROM outbox").fetchone()[0]=="RETRY"
