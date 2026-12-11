"""Real Mongo/API checks in a disposable database; never write test conversations to the demo DB."""
import os,json
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4
import pytest
import pymongo
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from backend.app.config import Settings
from backend.app.main import create_app
from shared.models import digest, iso, Snapshot, payload_from_raw
from collector_windows.agent.config import Config
from collector_windows.agent.database import connect
from collector_windows.agent.runtime import Runtime
from collector_windows.agent.spool import ingest_once
from collector_windows.agent.uploader import sync_once
import httpx

pytestmark=[pytest.mark.integration,pytest.mark.skipif(os.getenv('VINAFOOD_RUN_MANAGED_INTEGRATION')!='1',
             reason='Opt in to isolated Mongo integration with VINAFOOD_RUN_MANAGED_INTEGRATION=1')]
ROOT=Path(__file__).resolve().parents[2]


@pytest.fixture
def server():
    values=dotenv_values(ROOT/'.env')
    if values.get('APP_ENV')!='development':pytest.skip('Isolated local tests require development configuration')
    username=quote(values['MONGO_ROOT_USERNAME'],safe='');password=quote(values['MONGO_ROOT_PASSWORD'],safe='')
    uri=os.getenv('VINAFOOD_TEST_MONGO_URI') or f'mongodb://{username}:{password}@127.0.0.1:27018/?authSource=admin&directConnection=true'
    client=pymongo.MongoClient(uri,tz_aware=True,serverSelectionTimeoutMS=3000)
    try: client.admin.command('ping')
    except pymongo.errors.PyMongoError:
        client.close();pytest.skip('Isolated local Mongo connection unavailable')
    name='vinafood_managed_test_'+uuid4().hex
    token='synthetic-collector-token-'+uuid4().hex
    settings=Settings(mongo_uri=uri,mongo_db=name,admin_password='synthetic-password-'+uuid4().hex,
                      collector_token=token,env='development',cookie_secure=False)
    try:
        with TestClient(create_app(settings),base_url=settings.base_url) as web:
            response=web.post('/api/v1/auth/login',json={'username':settings.admin_username,'password':settings.admin_password})
            assert response.status_code==200
            web.headers['X-CSRF-Token']=response.json()['csrf_token']
            yield web,client[name],settings,{'Authorization':'Bearer '+token}
    finally:
        # This name is generated above, never accepted from configuration or user input.
        assert name.startswith('vinafood_managed_test_') and len(name)==len('vinafood_managed_test_')+32
        client.drop_database(name);client.close()


def create(web,settings,name='Synthetic group'):
    response=web.post('/api/v1/groups',json={'display_name':name,'zalo_group_name':name,'collector_id':settings.collector_id})
    assert response.status_code==201,response.text
    return response.json()


def sample_message(settings,gid=None,name=None,index=1):
    from collector_windows.tests.conftest import snapshot,raw
    value=snapshot([raw(frame='message-frame_synthetic_'+str(index),qid='synthetic-qid-'+str(index),text='Synthetic private body '+str(index))])
    value.update(collector_id=settings.collector_id,group_id=gid or settings.group_id,group_name=name or settings.group_name)
    return payload_from_raw(Snapshot.model_validate(value),value['messages'][0]).model_copy(update={'event_id':uuid4()})


def test_message_trash_restore_and_physical_delete_with_replay_protection(server):
    from bson import ObjectId
    web,db,settings,auth=server
    repo=web.app.state.repo
    messages=[sample_message(settings,index=i) for i in (1,2)]
    mids=[repo.ingest(m,settings.collector_id)[1] for m in messages]
    assert web.post('/api/v1/messages/trash',json={'ids':['invalid',mids[0]]}).status_code==422
    assert web.get('/api/v1/messages').json()['total']==2
    assert web.post('/api/v1/trash/messages/purge',json={'ids':[mids[0]]}).json()['changed']==0
    assert web.post('/api/v1/messages/trash',json={'ids':[mids[0],mids[0]]}).json()['changed']==1
    assert web.get('/api/v1/messages').json()['total']==1
    assert web.get('/api/v1/statistics/overview').json()['total']==1
    assert web.get('/api/v1/messages/'+mids[0]).status_code==404
    assert 'Synthetic private body 1' not in web.get('/api/v1/messages/export').text
    assert web.get('/api/v1/trash/messages').json()['total']==1
    assert repo.ingest(messages[0],settings.collector_id)[0]=='deleted'
    stale=db.messages.find_one({'_id':ObjectId(mids[0])})
    assert web.post('/api/v1/trash/messages/restore',json={'ids':[mids[0]]}).json()['changed']==1
    from backend.app.trash import deletion_receipt
    deletion_receipt(repo,stale,'trashed')
    assert db.message_deletions.find_one({'_id':ObjectId(mids[0])})['state']=='restored'
    assert repo.ingest(messages[0],settings.collector_id)[0]=='duplicate'
    assert web.get('/api/v1/messages').json()['total']==2
    web.post('/api/v1/messages/trash',json={'ids':mids})
    assert web.post('/api/v1/trash/messages/purge',json={'ids':[mids[0]]}).json()['changed']==1
    assert db.messages.find_one({'_id':ObjectId(mids[0])}) is None
    assert db.messages.find_one({'_id':ObjectId(mids[1])})['content_raw']=='Synthetic private body 2'
    receipt=db.message_deletions.find_one({'_id':ObjectId(mids[0])})
    assert receipt['state']=='purged'
    assert 'Synthetic private body' not in repr(receipt) and 'content_raw' not in receipt
    # Receipts written before scheduled recovery have no optional permission field.
    db.message_deletions.update_one({'_id':ObjectId(mids[0])},{'$unset':{'recovery_request_id':''}})
    legacy=web.get('/api/v1/collector/deletions',headers=auth)
    assert legacy.status_code==200 and legacy.json()['items'][0]['recovery_request_id'] is None
    assert web.post('/api/v1/trash/messages/restore',json={'ids':[mids[0]]}).json()['changed']==0
    replay=messages[0].model_copy(update={'event_id':uuid4()})
    assert repo.ingest(replay,settings.collector_id)[0]=='deleted'
    config=web.get('/api/v1/collector/config',headers=auth).json()
    assert next(g for g in config['groups'] if g['group_id']==settings.group_id)['history_initialized']


def test_group_trash_restore_paused_permanent_delete_retains_messages_and_filters(server):
    web,db,settings,auth=server
    gid=settings.group_id
    web.app.state.repo.ingest(sample_message(settings),settings.collector_id)
    assert web.post('/api/v1/groups/'+gid+'/trash',headers={'X-CSRF-Token':''}).status_code==403
    assert web.post('/api/v1/groups/'+gid+'/trash').json()['messages_retained']
    assert gid not in [g['group_id'] for g in web.get('/api/v1/groups').json()['items']]
    assert gid not in [g['group_id'] for g in web.get('/api/v1/collector/config',headers=auth).json()['groups']]
    assert web.get('/api/v1/messages',params={'group_id':gid}).json()['total']==1
    assert web.patch('/api/v1/groups/'+gid,json={'tracking_enabled':True}).status_code==404
    assert web.get('/api/v1/trash/groups').json()['total']==1
    assert web.post('/api/v1/trash/groups/restore',json={'ids':[gid]}).json()['changed']==1
    restored=db.groups.find_one({'group_id':gid})
    assert restored['tracking_enabled'] is False and restored['tracking_session_id'] is None
    web.post('/api/v1/groups/'+gid+'/trash')
    assert web.post('/api/v1/trash/groups/purge',json={'ids':[gid]}).json()['changed']==1
    assert db.groups.find_one({'group_id':gid}) is None
    web.app.state.repo.initialize()
    assert db.groups.find_one({'group_id':gid}) is None
    assert web.get('/api/v1/messages',params={'group_id':gid}).json()['total']==1
    assert any(g['group_id']==gid for g in web.get('/api/v1/groups').json()['options'])
    assert web.post('/api/v1/trash/groups/restore',json={'ids':[gid]}).json()['changed']==0


def test_collector_deletions_scoped_versioned_ack_and_readded_group(server):
    from shared.deletions import group_source
    web,db,settings,auth=server
    group=create(web,settings);report(web,settings,auth,group)
    group=web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':True}).json()
    message=sample_message(settings,group['group_id'],group['zalo_group_name'])
    mid=web.app.state.repo.ingest(message,settings.collector_id)[1]
    db.messages.update_many({'group_id':group['group_id']},{'$unset':{'source_key':''}})
    web.app.state.repo.initialize()
    assert db.messages.find_one({'group_id':group['group_id']})['source_key']==group_source(group)
    web.post('/api/v1/messages/trash',json={'ids':[mid]})
    web.post('/api/v1/trash/messages/purge',json={'ids':[mid]})
    feed=web.get('/api/v1/collector/deletions',headers=auth).json()
    assert len(feed['items'])==1 and feed['items'][0]['source_key']==group_source(group)
    assert web.get('/api/v1/collector/deletions',headers=auth,params={'known_version':feed['version']}).json()['unchanged']
    assert web.get('/api/v1/collector/deletions',headers=auth,params={'version':'old'}).status_code==409
    db.collectors.insert_one({'collector_id':'other','token_hash':digest('other-token'),'enabled':True,'allowed_group_ids':[]})
    other={'Authorization':'Bearer other-token'}
    assert web.get('/api/v1/collector/deletions',headers=other).json()['items']==[]
    ack={k:feed['items'][0][k] for k in ('message_id','change_id')};ack['state']='DONE'
    assert web.post('/api/v1/collector/deletions/ack',headers=other,json={'items':[ack]}).json()['accepted']==0
    assert web.post('/api/v1/collector/deletions/ack',headers=auth,json={'items':[{'message_id':mid}]}).status_code==422
    assert web.get('/api/v1/trash/cleanup').json()['pending_count']==1
    assert web.post('/api/v1/collector/deletions/ack',headers=auth,json={'items':[ack]}).json()['accepted']==1
    assert web.get('/api/v1/trash/cleanup').json()['pending_count']==0
    web.post('/api/v1/groups/'+group['group_id']+'/trash')
    web.post('/api/v1/trash/groups/purge',json={'ids':[group['group_id']]})
    new=create(web,settings);report(web,settings,auth,new)
    new=web.patch('/api/v1/groups/'+new['group_id'],json={'tracking_enabled':True}).json()
    replay=message.model_copy(update={'group_id':new['group_id'],'event_id':uuid4()})
    assert web.app.state.repo.ingest(replay,settings.collector_id)[0]=='deleted'
    assert next(g for g in web.get('/api/v1/collector/config',headers=auth).json()['groups'] if g['group_id']==new['group_id'])['history_initialized']


def test_deletion_pagination_and_group_isolation(server):
    web,db,settings,auth=server
    group=create(web,settings,'Separate group');repo=web.app.state.repo
    selected=[sample_message(settings,index=i) for i in (1,2,3)]
    mids=[repo.ingest(m,settings.collector_id)[1] for m in selected]
    other=sample_message(settings,group['group_id'],group['zalo_group_name'],index=1)
    other_id=repo.ingest(other,settings.collector_id)[1]
    web.post('/api/v1/messages/trash',json={'ids':mids})
    web.post('/api/v1/trash/messages/purge',json={'ids':mids})
    assert web.get('/api/v1/messages').json()['items'][0]['id']==other_id
    first=web.get('/api/v1/collector/deletions',headers=auth,params={'limit':2}).json()
    assert len(first['items'])==2 and first['next_cursor']
    last=web.get('/api/v1/collector/deletions',headers=auth,params={'limit':2,'version':first['version'],'after':first['next_cursor']}).json()
    assert len(last['items'])==1 and last['next_cursor'] is None
    assert {r['message_id'] for r in first['items']+last['items']}==set(mids)
    assert repo.ingest(other,settings.collector_id)[0]=='duplicate'


def report(web,settings,auth,group,**changes):
    status={k:group.get(k) for k in ('group_id','revision','tracking_session_id','verification_request_id')}
    status.update(state='VERIFIED',verified=True,observed_row_id='group-item-synthetic')
    status.update(changes)
    return web.post('/api/v1/collector/runtime-status',headers=auth,json={
        'collector_id':settings.collector_id,'config_revision':'synthetic','pad_state':'RUNNING',
        'last_pad_at':iso(),'groups':[status]})


def test_enable_without_pad_or_verification_and_resume_same_session(server):
    web,db,settings,auth=server
    group=create(web,settings)
    assert not group['tracking_enabled']
    enabled=web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':True}).json()
    assert enabled['tracking_enabled'] and enabled['tracking_session_id']
    assert not enabled.get('expected_row_id')
    assert report(web,settings,auth,enabled).json()['accepted_group_ids']==[group['group_id']]
    web.app.state.repo.initialize()
    assert db.groups.find_one({'group_id':group['group_id']})['tracking_enabled']
    assert web.patch('/api/v1/groups/'+group['group_id'],json={'zalo_group_name':'Changed'}).status_code==409
    paused=web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':False}).json()
    assert paused['enabled'] # Ingest remains open for already captured messages.
    assert report(web,settings,auth,paused).status_code==200
    resumed=web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':True}).json()
    assert resumed['tracking_session_id']==enabled['tracking_session_id']


def test_collector_scope_stale_reports_and_csrf(server):
    web,db,settings,auth=server
    group=create(web,settings)
    assert web.post('/api/v1/groups',json={'display_name':'bad','zalo_group_name':'bad','collector_id':'missing'}).status_code==422
    assert web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':True},headers={'X-CSRF-Token':''}).status_code==403
    db.collectors.insert_one({'collector_id':'other','token_hash':digest('other-token'),'enabled':True,'allowed_group_ids':[]})
    other={'Authorization':'Bearer other-token'}
    assert web.get('/api/v1/collector/config',headers=other).json()['groups']==[]
    assert report(web,settings,other,group).status_code==403
    stale={**group,'revision':group['revision']+1}
    assert report(web,settings,auth,stale).json()['accepted_group_ids']==[]
    assert not db.groups.find_one({'group_id':group['group_id']}).get('runtime_status')


def test_group_lists_and_config_are_not_truncated_at_100(server):
    web,db,settings,auth=server
    from shared.models import utcnow
    documents=[dict(group_id='synthetic_'+str(i),display_name=str(i),zalo_group_name=str(i),collector_id=settings.collector_id,
                    revision=1,enabled=True,tracking_enabled=False,created_at=utcnow()) for i in range(150)]
    db.groups.insert_many(documents)
    assert len(web.get('/api/v1/groups').json()['items'])==151
    assert len(web.get('/api/v1/collector/config',headers=auth).json()['groups'])==151


def test_identity_edit_invalidates_verification_and_clears_old_pin(server):
    web,db,settings,auth=server
    group=create(web,settings);report(web,settings,auth,group)
    response=web.patch('/api/v1/groups/'+group['group_id'],json={'zalo_group_name':'New name','expected_row_id':None})
    changed=response.json()
    assert changed['runtime_status'] is None and changed['expected_row_id'] is None
    assert changed['verification_request_id'] is None
    assert report(web,settings,auth,group).json()['accepted_group_ids']==[]


def test_same_zalo_group_reports_conflict_but_operator_can_always_toggle(server):
    web,db,settings,auth=server
    first=create(web,settings,'First');report(web,settings,auth,first)
    assert web.patch('/api/v1/groups/'+first['group_id'],json={'tracking_enabled':True}).status_code==200
    second=create(web,settings,'Second')
    assert report(web,settings,auth,second).status_code==409
    response=web.patch('/api/v1/groups/'+second['group_id'],json={'tracking_enabled':True})
    assert response.status_code==200


def test_new_group_spool_to_mongo_and_pause_does_not_block_upload(server,tmp_path,monkeypatch):
    from collector_windows.tests.test_managed_runtime import establish,scan_data,state
    web,mongo,settings,auth=server
    group=create(web,settings);report(web,settings,auth,group)
    group=web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':True}).json()
    config=Config(root_dir=str(tmp_path),collector_id=settings.collector_id);config.folders()
    monkeypatch.setenv(config.collector_token_env,settings.collector_token)
    db=connect(config.root)
    try:
        runtime=Runtime(db,config)
        initial_config=web.get('/api/v1/collector/config',headers=auth).json()
        assert not next(g for g in initial_config['groups'] if g['group_id']==group['group_id'])['has_messages']
        runtime.apply_config(initial_config)
        # Seed legacy group is paused and has no verification request; it must not consume PAD work.
        now=establish(runtime,group)
        db.execute('BEGIN IMMEDIATE');st=state(runtime,group['group_id'])
        runtime.scan(group,st,scan_data(group,[3,4,5]),now+6);runtime.save(group,st);db.commit()
        runtime.export_spool();assert ingest_once(db,config)['accepted']==5
        web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':False})
        def transport(request):
            response=web.request(request.method,request.url.raw_path.decode(),content=request.content,headers=dict(request.headers))
            return httpx.Response(response.status_code,content=response.content,headers=dict(response.headers))
        with httpx.Client(transport=httpx.MockTransport(transport)) as client:
            assert sync_once(db,config,client)['sent']==5
        rows=web.get('/api/v1/messages',params={'group_id':group['group_id']}).json()
        assert rows['total']==5
        assert {x['content_raw'] for x in rows['items']}=={'Synthetic '+str(i) for i in range(1,6)}
        assert all(x['collector_id']==settings.collector_id for x in rows['items'])
        refreshed=web.get('/api/v1/collector/config',headers=auth).json()
        assert refreshed['revision']!=initial_config['revision']
        assert next(g for g in refreshed['groups'] if g['group_id']==group['group_id'])['has_messages']
        checkpoint=state(runtime,group['group_id'])['anchor']
        # A config refresh after the first ACK must not restart initialization.
        runtime.apply_config(refreshed)
        assert state(runtime,group['group_id'])['baseline']
        assert state(runtime,group['group_id'])['anchor']==checkpoint
    finally:db.close()


def test_managed_runner_automatically_drives_pad_jobs_and_uploads_new_text(server,tmp_path,monkeypatch):
    import threading,time,sqlite3
    from collector_windows.agent import managed
    from collector_windows.agent.runtime_io import atomic_json
    from collector_windows.tests.test_managed_runtime import scan_data
    web,mongo,settings,auth=server
    group=create(web,settings);report(web,settings,auth,group)
    group=web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':True}).json()
    config=Config(root_dir=str(tmp_path),collector_id=settings.collector_id,poll_seconds=1,schedule_seconds=3,pad_auto_launch=False,
                  config_sync_seconds=1,runtime_report_seconds=1)
    config.folders();monkeypatch.setenv(config.collector_token_env,settings.collector_token)
    db=connect(config.root);finished=threading.Event();uploaded=threading.Event();failures=[]
    def transport(request):
        response=web.request(request.method,request.url.raw_path.decode(),content=request.content,headers=dict(request.headers))
        if request.url.path.endswith('/messages/batch') and response.status_code==200:
            if any(item['status']=='accepted' for item in response.json()['results']) and any(
                item['content_raw']=='Synthetic 3' for item in json.loads(request.content)['messages']):
                uploaded.set();(config.root/'data/agent.stop').touch()
        return httpx.Response(response.status_code,content=response.content,headers=dict(response.headers))
    real_client=httpx.Client
    monkeypatch.setattr(managed.httpx,'Client',lambda **kwargs:real_client(transport=httpx.MockTransport(transport),**kwargs))
    monkeypatch.setattr(managed.signal,'signal',lambda *args:None)
    def simulate_pad():
        connection=sqlite3.connect('file:'+str(config.root/'data/collector.db').replace('\\','/')+'?mode=ro',uri=True)
        seen=set();scans=0;deadline=time.monotonic()+20
        try:
            while not finished.is_set() and time.monotonic()<deadline:
                batch_row=connection.execute("SELECT value FROM runtime_meta WHERE key='batch'").fetchone()
                batch=json.loads(batch_row[0]) if batch_row else None
                if batch and batch['state']=='CLOSING':
                    atomic_json(config.root/'data/pad_runtime/result.json',{'job_id':'STOP','batch_id':batch['batch_id']})
                row=connection.execute("SELECT value FROM runtime_meta WHERE key='pending'").fetchone()
                job=json.loads(row[0]) if row else None
                if job and job['job_id'] not in seen:
                    seen.add(job['job_id']);op=job['operation']
                    if op=='watch':data={'ok':True,'code':'WATCH_OK','changed_group_ids':[]}
                    elif op=='scan':
                        scans+=1;data=scan_data(group,[1,2] if scans==1 else [2,3])
                    else:data={'ok':True,'code':'GROUP_VERIFIED' if op=='validate' else 'GROUP_CLICKED' if op=='navigate' else 'SCROLLED',
                               'observed_row_id':group['expected_row_id'],'at_top':True}
                    atomic_json(config.root/'data/pad_runtime/result.json',{'job_id':job['job_id'],'data':data})
                finished.wait(.02)
        except Exception as exc:failures.append(type(exc).__name__)
        finally:
            connection.close();(config.root/'data/agent.stop').touch()
    simulator=threading.Thread(target=simulate_pad,daemon=True);simulator.start()
    try:
        managed.run(db,config)
        assert not failures
        assert uploaded.is_set()
        rows=list(mongo.messages.find({'group_id':group['group_id']}))
        assert len(rows)==3 and {row['content_raw'] for row in rows}=={'Synthetic 1','Synthetic 2','Synthetic 3'}
        assert db.execute("SELECT count(*) FROM outbox WHERE status='ACKED'").fetchone()[0]==3
    finally:
        finished.set();simulator.join(timeout=2);db.close()


def test_scheduled_deletions_and_explicit_identity_scoped_recovery_to_mongo(server,tmp_path,monkeypatch):
    from collector_windows.tests.test_scheduled_runs import round_trip
    from collector_windows.tests.test_managed_runtime import state
    from collector_windows.agent.deletions import apply_snapshot,cleanup,blocked
    web,mongo,settings,auth=server
    group=create(web,settings);report(web,settings,auth,group)
    group=web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':True}).json()
    config=Config(root_dir=str(tmp_path),collector_id=settings.collector_id,pad_auto_launch=False);config.folders()
    monkeypatch.setenv(config.collector_token_env,settings.collector_token);db=connect(config.root)
    def transport(request):
        response=web.request(request.method,request.url.raw_path.decode(),content=request.content,headers=dict(request.headers))
        return httpx.Response(response.status_code,content=response.content,headers=dict(response.headers))
    try:
        runtime=Runtime(db,config);runtime.apply_config(web.get('/api/v1/collector/config',headers=auth).json())
        with httpx.Client(transport=httpx.MockTransport(transport)) as client:
            round_trip(runtime,group,list(range(1,51)),100);runtime.export_spool();ingest_once(db,config)
            assert sync_once(db,config,client)['sent']==50
            selected=list(mongo.messages.find({'group_id':group['group_id'],'qid_hash':{'$in':[digest('q'+str(n)) for n in (47,48,49)]}}))
            ids=[str(x['_id']) for x in selected]
            web.post('/api/v1/messages/trash',json={'ids':ids})
            assert web.post('/api/v1/trash/messages/purge',json={'ids':ids}).json()['changed']==3
            snapshot=web.get('/api/v1/collector/deletions',headers=auth).json();apply_snapshot(db,snapshot);cleanup(db,config)
            assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==47
            round_trip(runtime,group,list(range(40,53)),220);runtime.export_spool();ingest_once(db,config)
            assert sync_once(db,config,client)['sent']==2
            assert web.get('/api/v1/messages',params={'group_id':group['group_id']}).json()['total']==49
            candidates=web.get(f"/api/v1/groups/{group['group_id']}/recovery-candidates").json()
            assert candidates['total']==3 and 'content_raw' not in json.dumps(candidates)
            path=f"/api/v1/groups/{group['group_id']}/recoveries"
            request=web.post(path,json={'ids':ids[:2]}).json();rid=request['request_id']
            assert web.post(path,json={'ids':ids[:1]}).status_code==409
            assert 'content_raw' not in json.dumps(request)
            runtime.apply_config(web.get('/api/v1/collector/config',headers=auth).json())
            apply_snapshot(db,web.get('/api/v1/collector/deletions',headers=auth).json());cleanup(db,config)
            checkpoint=state(runtime,group['group_id'])['anchor']
            round_trip(runtime,group,[],230,recovery_numbers=list(range(40,53)))
            runtime.export_spool();assert ingest_once(db,config)['accepted']==2
            assert sync_once(db,config,client)['sent']==2
            assert state(runtime,group['group_id'])['anchor']==checkpoint
            for status in runtime.report():assert web.post('/api/v1/collector/runtime-status',json=status,headers=auth).status_code==200
            job=web.get(path).json()['items'][0]
            assert job['state']=='COMPLETED' and job['received_count']==2 and job['target_count']==2
            assert web.get('/api/v1/messages',params={'group_id':group['group_id']}).json()['total']==51
            forged=sample_message(settings,group['group_id'],group['zalo_group_name'],99).model_copy(update={'recovery_request_id':rid})
            assert web.app.state.repo.ingest(forged,settings.collector_id)[0]=='deleted'
            recovered=mongo.messages.find_one({'group_id':group['group_id'],'recovery_request_id':rid})
            apply_snapshot(db,web.get('/api/v1/collector/deletions',headers=auth).json())
            assert not blocked(db,group['group_id'],{**recovered,'recovery_request_id':None})
            from shared.models import Message
            replay={k:v for k,v in recovered.items() if k in Message.model_fields}
            assert web.app.state.repo.ingest(Message.model_validate(replay),settings.collector_id)[0]=='duplicate'
            mid=str(recovered['_id']);web.post('/api/v1/messages/trash',json={'ids':[mid]});web.post('/api/v1/trash/messages/purge',json={'ids':[mid]})
            assert web.app.state.repo.ingest(Message.model_validate(replay),settings.collector_id)[0]=='deleted'
            second=web.post(path,json={'ids':[mid]});assert second.status_code==201,second.text
            runtime.apply_config(web.get('/api/v1/collector/config',headers=auth).json())
            apply_snapshot(db,web.get('/api/v1/collector/deletions',headers=auth).json());cleanup(db,config)
            round_trip(runtime,group,[],240,recovery_numbers=list(range(40,53)))
            runtime.export_spool();assert ingest_once(db,config)['accepted']==1
            assert sync_once(db,config,client)['sent']==1
            assert mongo.messages.count_documents({'group_id':group['group_id']})==51
    finally:db.close()


def test_waiting_between_two_minute_rounds_is_healthy(server):
    from datetime import timedelta
    from shared.models import utcnow
    web,mongo,settings,auth=server
    group=create(web,settings)
    group=web.patch('/api/v1/groups/'+group['group_id'],json={'tracking_enabled':True}).json()
    status={k:group.get(k) for k in ('group_id','revision','tracking_session_id','verification_request_id')}
    status.update(state='WAITING',verified=True,observed_row_id='group-item-scheduled',last_scan_at=iso(utcnow()-timedelta(seconds=80)),
        next_run_at=iso(utcnow()+timedelta(seconds=40)))
    assert web.post('/api/v1/collector/runtime-status',headers=auth,json={'collector_id':settings.collector_id,
        'config_revision':'scheduled','pad_state':'WAITING','last_pad_at':iso(utcnow()-timedelta(seconds=80)),
        'next_run_at':status['next_run_at'],'groups':[status]}).status_code==200
    assert web.get('/api/v1/collectors').json()['items'][0]['status']=='HEALTHY'
