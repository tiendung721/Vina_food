import copy
import json
from uuid import uuid4
import pytest
from agent.runtime import Runtime, identity
from agent.spool import ingest_once
from agent.uploader import sync_once
from .conftest import raw
from shared.models import iso


def spec(gid='one', enabled=True, session='session_one', revision=1, has_messages=True):
    return dict(group_id=gid,display_name=gid,zalo_group_name='Group '+gid,revision=revision,
                tracking_enabled=enabled,tracking_session_id=session if enabled else None,
                verification_request_id='verify_'+gid,expected_row_id='group-item-'+gid,has_messages=has_messages)


def configure(runtime, specs, revision=None):
    runtime.apply_config(dict(schema_version=1,collector_id=runtime.config.collector_id,
                              revision=revision or str(uuid4()),groups=specs))


def scan_data(group, numbers, observed=None):
    messages=[raw('message-frame_'+str(n),'q'+str(n),'Synthetic '+str(n)) for n in numbers]
    return dict(ok=True,code='SCAN_OK' if numbers else 'EMPTY_OK',group_name=group['zalo_group_name'],
                group_verified=True,collected_at=observed or iso(),messages=messages,
                boundary_complete=bool(numbers),empty_verified=not numbers,
                visible_identities=[identity(x) for x in messages],
                diagnostics=dict(frame_count=len(messages),text_count=len(messages),skipped_non_text=0,possible_gap=False))


def state(runtime, gid='one'):
    return next(st for s,st in runtime.rows() if s['group_id']==gid)


def dispatch(runtime, now):
    runtime.tick(now)
    batch=runtime.meta('batch')
    if batch and batch['state']=='CLOSING':
        runtime.accept({'job_id':'STOP','batch_id':batch['batch_id']},now)
        runtime.tick(now)
    job=runtime.meta('pending')
    if job and job['operation']=='watch':
        runtime.accept({'job_id':job['job_id'],'data':dict(ok=True,code='WATCH_OK',changed_group_ids=[])},now)
        runtime.tick(now+.01); job=runtime.meta('pending')
    return job


def respond(runtime, job, data, now):
    return runtime.accept({'job_id':job['job_id'],'data':data},now)


def establish(runtime, group, ids=(1,2,3), now=100):
    # Exercise the actual file/job protocol, not just phase helpers.
    scanned=False
    for _ in range(40):
        job=dispatch(runtime,now)
        if not job and not runtime.meta('batch'):
            now=max(now,runtime.meta('next_run_at',now));job=dispatch(runtime,now)
        if job:
            op=job['operation']
            if op=='navigate': data=dict(ok=True,code='GROUP_CLICKED')
            elif op=='validate': data=dict(ok=True,code='GROUP_VERIFIED',observed_row_id=group['expected_row_id'])
            elif op in ('bottom','up'): data=dict(ok=True,code='SCROLLED',at_top=True)
            elif op=='scan':
                data=scan_data(group,ids);scanned=True
            else: raise AssertionError(op)
            respond(runtime,job,data,now)
        if scanned and state(runtime,group['group_id']).get('baseline'): return now
        now+=.6
    raise AssertionError('baseline not established')


def test_new_groups_start_from_baseline_then_upload_only_new_messages(db,config):
    runtime=Runtime(db,config); group=spec(); configure(runtime,[group])
    now=establish(runtime,group)
    assert db.execute('SELECT count(*) FROM runtime_exports').fetchone()[0]==0
    # Candidate timestamps are deliberately old: selection uses the observed frontier.
    runtime.db.execute('BEGIN IMMEDIATE')
    st=state(runtime);runtime.scan(group,st,scan_data(group,[2,3,4,5]),now+6);runtime.save(group,st);db.commit()
    runtime.export_spool();assert ingest_once(db,config)['accepted']==2
    payloads=[json.loads(r[0]) for r in db.execute('SELECT payload_json FROM messages')]
    assert {p['content_raw'] for p in payloads}=={'Synthetic 4','Synthetic 5'}
    assert all(p['group_id']=='one' for p in payloads)


def test_catchup_over_50_messages_is_not_truncated_and_survives_restart(db,config):
    runtime=Runtime(db,config); group=spec(); configure(runtime,[group]);now=establish(runtime,group,[1,2,3])
    for numbers in (list(range(80,121)),list(range(40,81))):
        st=state(runtime);runtime.scan(group,st,scan_data(group,numbers),now+6);runtime.save(group,st)
    assert db.execute('SELECT count(*) FROM runtime_exports').fetchone()[0]==0
    runtime=Runtime(db,config)
    st=state(runtime);runtime.scan(group,st,scan_data(group,list(range(2,41))),now+7);runtime.save(group,st)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==117
    assert not state(runtime)['possible_gap']
    assert state(runtime)['anchor']=='qid:q120'


def test_queued_publications_survive_pause_and_restart(db,config):
    runtime=Runtime(db,config); group=spec(); configure(runtime,[group]);now=establish(runtime,group)
    db.execute('BEGIN IMMEDIATE');st=state(runtime)
    runtime.scan(group,st,scan_data(group,[3,4]),now+6);runtime.save(group,st);db.commit()
    paused={**group,'tracking_enabled':False,'revision':2}
    configure(runtime,[paused]);runtime=Runtime(db,config);runtime.export_spool()
    assert ingest_once(db,config)['accepted']==1
    assert state(runtime)['phase']=='IDLE'
    # Re-enable retains the checkpoint and catches messages from the pause.
    resumed={**group,'tracking_session_id':'session_two','revision':3}
    configure(runtime,[resumed]);establish(runtime,resumed,[4,5,6],now+10)
    runtime.export_spool();ingest_once(db,config)
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==3


def test_configuration_change_cancels_inflight_job_and_rejects_stale_result(db,config):
    runtime=Runtime(db,config); group=spec();configure(runtime,[group])
    job=dispatch(runtime,100)
    configure(runtime,[{**group,'tracking_enabled':False,'revision':2}])
    assert not respond(runtime,job,scan_data(group,[1,2]),101)
    assert not state(runtime).get('baseline')
    assert db.execute('SELECT count(*) FROM runtime_exports').fetchone()[0]==0


def test_adding_a_group_does_not_cancel_another_groups_verification(db,config):
    runtime=Runtime(db,config); first=spec(enabled=False);configure(runtime,[first])
    configure(runtime,[first,spec('two',False)])
    assert state(runtime)['phase']=='SEARCH'
    assert state(runtime)['state']=='PENDING'


def test_scheduler_keeps_navigation_and_scan_in_same_group_visit(db,config):
    runtime=Runtime(db,config); groups=[spec(),spec('two',session='session_two')];configure(runtime,groups)
    visited=[]
    now=100
    for _ in range(30):
        job=dispatch(runtime,now)
        if job:
            group=next(g for g in groups if g['group_id']==job['group_id'])
            visited.append((group['group_id'],job['operation']))
            data=scan_data(group,[1,2,3]) if job['operation']=='scan' else dict(ok=True,
                code='GROUP_VERIFIED' if job['operation']=='validate' else 'GROUP_CLICKED' if job['operation']=='navigate' else 'SCROLLED',
                observed_row_id=group['expected_row_id'])
            respond(runtime,job,data,now)
        if all(st.get('baseline') for _,st in runtime.rows()):break
        now+=.6
    assert visited[:4]==[('one','navigate'),('one','validate'),('one','bottom'),('one','scan')]
    assert all(st.get('baseline') for _,st in runtime.rows())


def test_unrecoverable_gap_never_emits_unknown_history(db,config):
    runtime=Runtime(db,config); group=spec();configure(runtime,[group]);now=establish(runtime,group)
    for _ in range(4):
        st=state(runtime);runtime.scan(group,st,scan_data(group,[10,11,12]),now+6);runtime.save(group,st)
    assert state(runtime)['last_error_code']=='CHECKPOINT_NOT_REACHED'
    assert state(runtime)['possible_gap']
    assert not list((config.root/'data/spool').glob('*.json'))


def test_timeout_isolated_and_unauthorized_spool_quarantined(db,config):
    from .conftest import snapshot,write
    runtime=Runtime(db,config);configure(runtime,[spec(),spec('two',session='session_two')])
    job=dispatch(runtime,100);runtime.tick(job['deadline']+.01)
    assert state(runtime,job['group_id'])['last_error_code']=='PAD_JOB_TIMEOUT'
    forged=snapshot();forged.update(group_id='two',group_name='Group two',tracking_session_id='unknown')
    write(config,forged)
    assert ingest_once(db,config)['diagnostics']==1


def test_invalid_result_rolls_back_and_is_quarantined(db,config):
    from agent.runtime_io import atomic_json
    runtime=Runtime(db,config);group=spec();configure(runtime,[group]);establish(runtime,group)
    dispatch(runtime,110)  # PAD acknowledges the previous round before the next due time.
    now=runtime.meta('next_run_at')
    for _ in range(10):
        job=dispatch(runtime,now)
        if job and job['operation']=='scan':break
        if job:respond(runtime,job,dict(ok=True,code='GROUP_VERIFIED',observed_row_id=group['expected_row_id']),now)
        now+=1
    data=scan_data(group,[3,4]);data['messages'][0]['unexpected']=True
    atomic_json(runtime.folder/'result.json',dict(job_id=job['job_id'],data=data))
    runtime.tick(now+1)
    assert list((config.root/'data/quarantine').glob('pad_result_*.json'))
    assert db.execute('SELECT count(*) FROM runtime_exports').fetchone()[0]==0


def test_many_groups_no_hard_configuration_limit(db,config):
    runtime=Runtime(db,config);configure(runtime,[spec(str(i),False) for i in range(550)])
    assert len(runtime.rows())==550
    assert sum(len(r['groups']) for r in runtime.report())==550


def test_empty_rendering_cannot_be_mistaken_for_an_empty_group(db,config):
    runtime=Runtime(db,config);group=spec();configure(runtime,[group])
    st=state(runtime);data=scan_data(group,[]);data['empty_verified']=False
    runtime.scan(group,st,data,100);runtime.save(group,st)
    assert st['last_error_code']=='BASELINE_UNVERIFIED' and not st['baseline']
    assert db.execute('SELECT count(*) FROM runtime_sessions').fetchone()[0]==0


def history_page(runtime,group,numbers,now=100,at_top=False):
    for _ in range(35):
        job=dispatch(runtime,now)
        if not job and not runtime.meta('batch'):
            now=max(now,runtime.meta('next_run_at',now));job=dispatch(runtime,now)
        if job:
            op=job['operation']
            if op=='scan':
                respond(runtime,job,scan_data(group,numbers),now)
                return now
            data=dict(ok=True,code='GROUP_VERIFIED' if op=='validate' else 'GROUP_CLICKED' if op=='navigate' else 'SCROLLED',
                      observed_row_id=group['expected_row_id'],at_top=at_top)
            respond(runtime,job,data,now)
        now+=1
    raise AssertionError('No scan job dispatched')


def test_initial_history_merges_overlapping_pages_and_keeps_latest_50(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=False);configure(runtime,[group])
    now=history_page(runtime,group,list(range(81,101)))
    assert state(runtime)['state']=='BACKFILLING'
    assert db.execute('SELECT count(*) FROM runtime_exports').fetchone()[0]==0
    now=history_page(runtime,group,list(range(61,86)),now+1)
    runtime=Runtime(db,config)  # Restart in the middle of the initial fetch.
    history_page(runtime,group,list(range(41,66)),now+1)
    assert state(runtime)['initial_history_count']==50
    assert state(runtime)['initial_history_reason']=='TARGET_REACHED'
    assert state(runtime)['anchor']=='qid:q100'
    runtime.export_spool();assert ingest_once(db,config)['accepted']==50
    payloads=[json.loads(r[0]) for r in db.execute('SELECT payload_json FROM messages')]
    assert {p['content_raw'] for p in payloads}=={'Synthetic '+str(i) for i in range(51,101)}
    assert all(json.loads(r[0])['scan_mode']=='initial_backfill' for r in db.execute('SELECT snapshot_json FROM runtime_exports'))


def test_short_history_finishes_with_actual_count_without_refetch_on_restart(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=False);configure(runtime,[group])
    now=establish(runtime,group,list(range(1,13)))
    assert state(runtime)['initial_history_count']==12
    assert state(runtime)['initial_history_reason']=='HISTORY_EXHAUSTED'
    runtime.export_spool();assert ingest_once(db,config)['accepted']==12
    runtime=Runtime(db,config);configure(runtime,[{**group,'has_messages':True}])
    history_page(runtime,group,list(range(1,14)),now+10)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==1
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==13
    assert state(runtime)['initial_history_count']==12


def test_history_receipt_survives_pause_even_before_pending_snapshot_is_ingested(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=False);configure(runtime,[group])
    history_page(runtime,group,list(range(1,61)))
    assert runtime.meta('history_initialized:one')['count']==50
    # Pending publications are data too: no second history fetch in a fresh tracking session.
    configure(runtime,[{**group,'tracking_enabled':False,'revision':2}])
    resumed={**group,'tracking_session_id':'new_session','revision':3}
    configure(runtime,[resumed]);establish(runtime,resumed,list(range(20,81)),200)
    assert state(runtime)['initial_history'] is False
    runtime.export_spool();assert ingest_once(db,config)['accepted']==70
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==70


def test_server_existing_data_skips_history_when_local_database_is_empty(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=True);configure(runtime,[group])
    establish(runtime,group,list(range(1,61)))
    assert not state(runtime)['initial_history']
    assert db.execute('SELECT count(*) FROM runtime_exports').fetchone()[0]==0


def test_cleared_group_without_history_receipt_gets_initial_history_again(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=False);configure(runtime,[group])
    history_page(runtime,group,list(range(1,51)))
    runtime.export_spool();ingest_once(db,config)
    # Reproduce an explicit full history purge (server, local messages, publications, receipts).
    for table in ('spool_members','outbox','message_aliases','messages','spool_files','runtime_exports','runtime_sessions','runtime_meta','runtime_groups'):
        db.execute('DELETE FROM '+table)
    runtime=Runtime(db,config);configure(runtime,[group]);history_page(runtime,group,list(range(101,151)),200)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==50
    assert {json.loads(r[0])['content_raw'] for r in db.execute('SELECT payload_json FROM messages')}=={'Synthetic '+str(i) for i in range(101,151)}


def test_live_arrival_during_initial_history_is_collected_after_frozen_frontier(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=False);configure(runtime,[group])
    now=history_page(runtime,group,list(range(81,101)))
    now=history_page(runtime,group,list(range(61,86)),now+1)
    now=history_page(runtime,group,list(range(41,66)),now+1)
    # q101 arrived while the initial reader was above the bottom of the chat.
    history_page(runtime,group,list(range(95,102)),now+1)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==51
    assert state(runtime)['anchor']=='qid:q101'


def test_initial_history_scroll_limit_reports_partial_result(db,config):
    config.history_max_scrolls=1
    runtime=Runtime(db,config);group=spec(has_messages=False);configure(runtime,[group])
    now=history_page(runtime,group,list(range(81,101)))
    history_page(runtime,group,list(range(61,86)),now+1)
    assert state(runtime)['initial_history_count']==40
    assert state(runtime)['initial_history_reason']=='SCROLL_LIMIT'
    assert state(runtime)['possible_gap']
    runtime.export_spool();assert ingest_once(db,config)['accepted']==40


def test_upgrade_empty_old_policy_group_starts_history_but_keeps_existing_group_checkpoint(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=True);configure(runtime,[group])
    now=establish(runtime,group)
    st=state(runtime);st.pop('initial_history');runtime.save(group,st)
    db.execute("DELETE FROM runtime_meta WHERE key='history_initialized:one'")
    configure(runtime,[{**group,'has_messages':False}])
    assert state(runtime)['initial_history'] and not state(runtime)['baseline']
    history_page(runtime,group,list(range(1,51)),now+10)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==50
    st=state(runtime);checkpoint=st['anchor'];st.pop('initial_history');runtime.save(group,st)
    db.execute("DELETE FROM runtime_meta WHERE key='history_initialized:one'")
    configure(runtime,[{**group,'has_messages':False}])
    assert not state(runtime)['initial_history'] and state(runtime)['baseline']
    assert state(runtime)['anchor']==checkpoint


def test_verified_empty_group_initializes_once_and_catches_messages_sent_while_paused(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=False);configure(runtime,[group])
    establish(runtime,group,[])
    assert runtime.meta('history_initialized:one')['count']==0
    configure(runtime,[{**group,'tracking_enabled':False,'revision':2}])
    resumed={**group,'tracking_session_id':'session_again','revision':3}
    configure(runtime,[resumed]);now=establish(runtime,resumed,[1,2],200)
    assert not state(runtime)['initial_history']
    history_page(runtime,resumed,[2,3],now+6)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==3


def test_initial_history_scrolls_past_media_only_pages_instead_of_stopping_for_no_new_text(db,config):
    runtime=Runtime(db,config);group=spec(has_messages=False);configure(runtime,[group])
    pages=[(list(range(81,101)),set(range(81,101))),
           (list(range(61,86)),set(range(81,86))),
           (list(range(41,66)),set()),
           (list(range(21,46)),set(range(21,41))),
           (list(range(1,26)),set(range(1,26)))]
    for index,(numbers,texts) in enumerate(pages):
        data=scan_data(group,numbers)
        data['messages']=[item for item in data['messages'] if int(item['qid'][1:]) in texts]
        data['diagnostics']['text_count']=len(data['messages'])
        data['diagnostics']['skipped_non_text']=len(numbers)-len(data['messages'])
        st=state(runtime);st['scrolls']=index
        runtime.scan(group,st,data,100+index);runtime.save(group,st)
    assert state(runtime)['initial_history_reason']=='TARGET_REACHED'
    runtime.export_spool();assert ingest_once(db,config)['accepted']==50
    assert {json.loads(r[0])['content_raw'] for r in db.execute('SELECT payload_json FROM messages')}=={
        'Synthetic '+str(i) for i in [*range(11,41),*range(81,101)]}


def test_paused_empty_group_waits_for_enable_before_loading_history(db,config):
    runtime=Runtime(db,config);group=spec(enabled=False,has_messages=False);configure(runtime,[group])
    st=state(runtime);st.update(verified=True,state='STARTING',phase='SEARCH',baseline=False)
    runtime.save(group,st);configure(runtime,[group])
    assert state(runtime)['initial_history'] and not state(runtime)['baseline']
    assert state(runtime)['state']=='VERIFIED' and state(runtime)['phase']=='IDLE'
    assert db.execute('SELECT count(*) FROM runtime_exports').fetchone()[0]==0
