import json
import sqlite3
from uuid import uuid4
import httpx
import pytest
from agent.deletions import apply_snapshot,cleanup,blocked,browser_blocks,remove_local_message
from agent.spool import process_file
from agent.uploader import sync_once
from agent.outbox import finish
from agent.runtime import Runtime
from shared.models import digest,iso
from .conftest import snapshot,raw,write
from .test_managed_runtime import spec,configure,establish,scan_data,state


def rule(**changes):
    return dict(message_id='1'*24,group_id='pws_demo',group_name='Nhóm kiểm soát issue PWS (Tạm thời)',
        source_key='group:pws_demo',event_id=str(uuid4()),qid_hash=digest('SYNTHETIC_QID_1'),
        frame_id='message-frame_1795681800000',state='purged',change_id=uuid4().hex,**changes)


def test_selective_cleanup_removes_body_from_sqlite_raw_jsonl_backups_and_outbox(db,config):
    selected=raw(text='SYNTHETIC_ERASE_BODY_1')
    kept=raw(frame='message-frame_keep',qid='qid-keep',text='SYNTHETIC_KEEP_BODY_2')
    data=snapshot([selected,kept]);data['diagnostics'].update(frame_count=2,text_count=2)
    assert process_file(db,config,write(config,data))['accepted']==2
    export=config.root/'data/exports/test.jsonl'
    export.write_text('\n'.join(r[0] for r in db.execute('SELECT payload_json FROM messages')),encoding='utf-8')
    backups=config.root/'data/backups';backups.mkdir()
    copy=sqlite3.connect(backups/'test.sqlite3');db.backup(copy);copy.close()
    apply_snapshot(db,{'version':'one','items':[rule()]});cleanup(db,config)
    assert [json.loads(r[0])['content_raw'] for r in db.execute('SELECT payload_json FROM messages')]==['SYNTHETIC_KEEP_BODY_2']
    assert db.execute('SELECT count(*) FROM outbox').fetchone()[0]==1
    assert db.execute('SELECT cleanup_state FROM local_deletions').fetchone()[0]=='DONE'
    assert 'history_initialized:pws_demo' in [r[0] for r in db.execute('SELECT key FROM runtime_meta')]
    for path in list((config.root/'data/archive').glob('*.json'))+[export,config.root/'data/collector.db',backups/'test.sqlite3']:
        blob=path.read_bytes();assert b'SYNTHETIC_ERASE_BODY_1' not in blob
        assert b'SYNTHETIC_KEEP_BODY_2' in blob
    assert len(export.read_text(encoding='utf-8').splitlines())==1
    # An old spool snapshot cannot reinsert the permanently deleted text.
    replay=write(config,data,name='replay.json');process_file(db,config,replay)
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==1
    assert all(b'SYNTHETIC_ERASE_BODY_1' not in p.read_bytes() for p in (config.root/'data/archive').glob('*.json'))


def test_restore_unblocks_and_does_not_repeat_initial_history(db,config):
    value=rule();value['state']='trashed'
    apply_snapshot(db,{'version':'one','items':[value]})
    assert blocked(db,'pws_demo',raw(),raw=True)
    value.update(state='restored',change_id=uuid4().hex)
    apply_snapshot(db,{'version':'two','items':[value]})
    assert not blocked(db,'pws_demo',raw(),raw=True)
    assert browser_blocks(db,'pws_demo')==[]
    assert db.execute('SELECT cleanup_state FROM local_deletions').fetchone()[0]=='DONE'


def test_stable_zalo_scope_blocks_new_internal_group_and_cleans_queued_exports(db,config):
    scope='zalo:'+digest('group-item-shared')
    group=spec('new',has_messages=True);group['source_key']=scope
    runtime=Runtime(db,config);configure(runtime,[group]);now=establish(runtime,group)
    st=state(runtime,'new');runtime.scan(group,st,scan_data(group,[3,4,5]),now+6);runtime.save(group,st)
    value=rule();value.update(source_key=scope,qid_hash=digest('q4'),frame_id='message-frame_4')
    apply_snapshot(db,{'version':'one','items':[value]});cleanup(db,config)
    assert blocked(db,'new',raw('message-frame_4','q4','Synthetic 4'),raw=True)
    runtime.export_spool();assert process_file(db,config,next((config.root/'data/spool').glob('*.json')))['accepted']==1
    assert json.loads(db.execute('SELECT payload_json FROM messages').fetchone()[0])['content_raw']=='Synthetic 5'
    assert all(b'Synthetic 4' not in p.read_bytes() for p in (config.root/'data/archive').glob('*.json'))


def test_binary_backup_cleanup_is_reported_pending(db,config):
    folder=config.root/'data/backups';folder.mkdir();(folder/'fixture.archive.gz').write_bytes(b'fake-backup')
    apply_snapshot(db,{'version':'one','items':[rule()]});cleanup(db,config)
    assert db.execute('SELECT cleanup_state FROM local_deletions').fetchone()[0]=='BACKUP_PENDING'


def test_uploader_drops_deleted_ack_and_tolerates_ack_arriving_after_cleanup(db,config):
    process_file(db,config,write(config,snapshot()))
    def reply(request):
        body=json.loads(request.content)
        return httpx.Response(200,json={'schema_version':1,'batch_id':body['batch_id'],'results':[
            {'item_index':i,'event_id':m['event_id'],'status':'deleted','error_code':'MESSAGE_DELETED','retryable':False}
            for i,m in enumerate(body['messages'])]})
    with httpx.Client(transport=httpx.MockTransport(reply)) as client:sync_once(db,config,client)
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==0
    finish(db,'already-deleted','RETRY','NETWORK_ERROR')
    finish(db,'already-deleted','ACKED',observed_at=iso())


def test_rules_validated_before_mutating_local_state(db):
    with pytest.raises(ValueError):apply_snapshot(db,{'version':'bad','items':[{'message_id':'bad'}]})
    assert not db.execute('SELECT * FROM local_deletions').fetchall()


def test_redaction_recovery_preserves_ledger_and_other_group_same_alias(db,config):
    import hashlib
    data=snapshot();process_file(db,config,write(config,data))
    archived=next((config.root/'data/archive').glob('*.json'))
    original_hash=hashlib.sha256(archived.read_bytes()).hexdigest()
    other=snapshot();other['group_id']='other'
    other_path=config.root/'data/archive/other.json';other_path.write_text(json.dumps(other),encoding='utf-8')
    apply_snapshot(db,{'version':'one','items':[rule()]});cleanup(db,config)
    clean_hash=hashlib.sha256(archived.read_bytes()).hexdigest();assert original_hash!=clean_hash
    assert json.loads(other_path.read_text(encoding='utf-8'))['messages']==other['messages']
    # Simulate a crash after atomic rewrite, before the SQLite hash ledger update.
    db.execute('UPDATE spool_files SET file_hash=?',(original_hash,))
    db.execute("UPDATE local_deletions SET cleanup_state='PENDING'")
    cleanup(db,config)
    assert db.execute('SELECT file_hash FROM spool_files').fetchone()[0]==clean_hash
