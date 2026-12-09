import json
import shutil
import subprocess
from uuid import uuid4
from agent.runtime import Runtime
from agent.pad_launcher import PadLauncher
from agent.spool import ingest_once
from agent.deletions import apply_snapshot, cleanup, blocked, redact_snapshot
from shared.models import digest
from .test_managed_runtime import spec, configure, state, scan_data


def round_trip(runtime, group, numbers, now, recovery_numbers=None):
    """A PAD simulator that exits and acknowledges completion of one actual round."""
    started=False
    for _ in range(300):
        runtime.tick(now)
        batch=runtime.meta('batch');job=runtime.meta('pending')
        if batch:started=True
        if batch and batch['state']=='CLOSING':
            assert 'job_id:"STOP"' in (runtime.folder/'current.js').read_text(encoding='utf-8')
            assert runtime.accept({'job_id':'STOP','batch_id':batch['batch_id']},now)
            return now
        if job:
            op=job['operation']
            if op=='scan':data=scan_data(group,recovery_numbers if job.get('recovery_request_id') else numbers)
            else:data=dict(ok=True,code='GROUP_VERIFIED',
                observed_row_id=group.get('expected_row_id') or 'group-item-one',at_top=True)
            assert runtime.accept({'job_id':job['job_id'],'data':data},now)
        now+=1
    raise AssertionError(('Round did not finish',started,runtime.meta('batch')))


def test_first_fifty_then_three_then_two_and_pad_stops_between_rounds(db,config):
    group=spec(has_messages=False);runtime=Runtime(db,config);configure(runtime,[group])
    assert config.schedule_seconds==120
    round_trip(runtime,group,list(range(1,51)),100)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==50
    assert state(runtime)['anchor']=='qid:q50'
    runtime.tick(219);assert runtime.meta('pending') is None and runtime.meta('batch') is None
    assert runtime.report(219)[0]['pad_state']=='WAITING'
    round_trip(runtime,group,list(range(48,54)),220)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==3
    assert state(runtime)['last_run_new_count']==3
    runtime=Runtime(db,config)  # Restart during the scheduled wait.
    round_trip(runtime,group,list(range(51,56)),340)
    runtime.export_spool();assert ingest_once(db,config)['accepted']==2
    assert state(runtime)['last_run_new_count']==2
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==55


def test_deleted_history_is_not_refilled_by_normal_round(db,config):
    group=spec(has_messages=False);runtime=Runtime(db,config);configure(runtime,[group])
    round_trip(runtime,group,list(range(1,51)),100);runtime.export_spool();ingest_once(db,config)
    rules=[]
    for index in (47,48,49):
        rules.append(dict(message_id=f'{index:024x}',group_id='one',group_name=group['zalo_group_name'],source_key='group:one',
            event_id=str(uuid4()),qid_hash=digest('q'+str(index)),frame_id='message-frame_'+str(index),state='purged',change_id=uuid4().hex))
    apply_snapshot(db,{'version':'deleted','items':rules});cleanup(db,config)
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==47
    runtime=Runtime(db,config)
    round_trip(runtime,group,list(range(40,53)),220);runtime.export_spool();ingest_once(db,config)
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==49
    assert state(runtime)['anchor']=='qid:q52'


def test_selected_recovery_uses_own_session_and_does_not_move_live_checkpoint(db,config):
    group=spec(has_messages=False);runtime=Runtime(db,config);configure(runtime,[group])
    round_trip(runtime,group,list(range(1,51)),100);runtime.export_spool();ingest_once(db,config)
    rid=uuid4().hex
    rule=dict(message_id='1'*24,group_id='one',group_name=group['zalo_group_name'],source_key='group:one',event_id=str(uuid4()),
        qid_hash=digest('q20'),frame_id='message-frame_20',state='purged',change_id=uuid4().hex,recovery_request_id=rid)
    apply_snapshot(db,{'version':'recover','items':[rule]});cleanup(db,config)
    request=dict(request_id=rid,group_id='one',source_key='group:one',zalo_group_name=group['zalo_group_name'],
        expected_row_id=group['expected_row_id'],revision=1,targets=[rule])
    runtime.apply_config(dict(collector_id=config.collector_id,revision='recovery',groups=[group],recoveries=[request]))
    round_trip(runtime,group,[],110,recovery_numbers=list(range(10,31)))
    assert state(runtime)['anchor']=='qid:q50'
    assert next(st for s,st in runtime.recovery_rows())['found_ids']==['1'*24]
    runtime.export_spool();assert ingest_once(db,config)['accepted']==1
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==50
    assert runtime.meta('next_run_at')==220
    recovered=json.loads(db.execute("SELECT payload_json FROM messages WHERE qid_hash=?",(digest('q20'),)).fetchone()[0])
    assert recovered['recovery_request_id']==rid
    assert blocked(db,'one',recovered) is False
    assert blocked(db,'one',{**recovered,'recovery_request_id':None}) is True


def test_launcher_only_starts_once_and_long_round_does_not_overlap(db,config):
    group=spec();runtime=Runtime(db,config);configure(runtime,[group]);runtime.tick(100)
    calls=[];launcher=PadLauncher(config,opener=calls.append)
    launcher.tick(runtime);launcher.tick(runtime)
    assert len(calls)==1 and 'workflowName=Zalo_Multi_Group_Common' in calls[0]
    assert 'runId=' in calls[0]
    original=runtime.meta('batch')['batch_id']
    # A navigation retry still belongs to the existing round after the next due time.
    pending=runtime.meta('pending');pending['deadline']=500;runtime.set_meta('pending',pending)
    runtime.tick(221);launcher.tick(runtime)
    assert runtime.meta('batch')['batch_id']==original and len(calls)==1


def test_batch_guard_and_idle_transport_do_not_end_a_running_round(db,config):
    group=spec();runtime=Runtime(db,config);configure(runtime,[group]);runtime.tick(100)
    text=(runtime.folder/'current.js').read_text(encoding='utf-8')
    assert 'padBatchId!==' in text
    job=runtime.meta('pending')
    runtime.accept({'job_id':job['job_id'],'data':dict(ok=True,code='GROUP_CLICKED')},101)
    assert 'job_id:""' in (runtime.folder/'current.js').read_text(encoding='utf-8')


def test_old_or_missing_pad_batch_cannot_execute_the_next_round(db,config):
    group=spec();runtime=Runtime(db,config);configure(runtime,[group]);runtime.tick(100)
    source=(runtime.folder/'current.js').read_text(encoding='utf-8')
    node=shutil.which('node')
    assert node,'Node is required by the frontend and transport verification'
    old=subprocess.run([node,'-e','const padBatchId="old-round";'+source+';process.stdout.write(ExecuteScript());'],capture_output=True,text=True,check=True)
    assert json.loads(old.stdout)=={'job_id':'STOP','batch_id':'old-round'}
    legacy=subprocess.run([node,'-e',source+';process.stdout.write(ExecuteScript());'],capture_output=True,text=True,check=True)
    assert json.loads(legacy.stdout)['data']['code']=='PAD_FLOW_UPDATE_REQUIRED'


def test_disabled_group_without_manual_verification_does_not_launch_pad(db,config):
    group={**spec(enabled=False),'verification_request_id':None}
    runtime=Runtime(db,config);configure(runtime,[group]);runtime.tick(100)
    assert runtime.meta('batch') is None and runtime.meta('pending') is None


def test_recovery_scrolls_older_than_latest_fifty_and_reports_missing_targets(db,config):
    group=spec(has_messages=False);runtime=Runtime(db,config);configure(runtime,[group])
    round_trip(runtime,group,list(range(51,101)),100)
    group={**group,'tracking_enabled':False,'revision':2}
    rid=uuid4().hex
    targets=[dict(message_id=f'{n:024x}',group_id='one',group_name=group['zalo_group_name'],source_key='group:one',event_id=str(uuid4()),
        qid_hash=digest('q'+str(n)),frame_id='message-frame_'+str(n),state='purged',change_id=uuid4().hex,recovery_request_id=rid) for n in (10,999)]
    apply_snapshot(db,{'version':'recover','items':targets})
    request=dict(request_id=rid,group_id='one',source_key='group:one',zalo_group_name=group['zalo_group_name'],
        expected_row_id=group['expected_row_id'],revision=2,targets=targets)
    runtime.apply_config(dict(collector_id=config.collector_id,revision='recover',groups=[group],recoveries=[request]))
    scans=0;now=110
    for _ in range(100):
        runtime.tick(now);job=runtime.meta('pending')
        if job:
            if job['operation']=='scan':
                scans+=1;data=scan_data(group,list(range(80,101)) if scans==1 else list(range(1,21)))
            else:data=dict(ok=True,code='GROUP_VERIFIED',observed_row_id=group['expected_row_id'],at_top=job['operation']=='up')
            runtime.accept({'job_id':job['job_id'],'data':data},now)
        states=runtime.recovery_rows()
        if states and states[0][1]['state']=='SCANNED':break
        now+=1
    result=runtime.recovery_rows()[0][1]
    assert scans==2 and result['found_ids']==[f'{10:024x}']
    assert result['last_error_code']=='RECOVERY_INCOMPLETE'
    assert state(runtime)['anchor']=='qid:q100'
