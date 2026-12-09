"""Synchronize content-free deletion rules and redact only selected local message bodies."""
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from shared.deletions import DeletionRule,matches
from shared.models import iso
from .runtime_io import atomic_text


def rules(db):
    return [json.loads(row['rule_json']) for row in db.execute('SELECT rule_json FROM local_deletions')]


def source_for(db,gid,session_id=None):
    tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    session_columns={row[1] for row in db.execute('PRAGMA table_info(runtime_sessions)')}
    if session_id and 'source_key' in session_columns:
        row=db.execute('SELECT source_key FROM runtime_sessions WHERE session_id=?',(session_id,)).fetchone()
        if row and row[0]:return row[0]
    row=db.execute('SELECT spec_json FROM runtime_groups WHERE group_id=?',(gid,)).fetchone() if 'runtime_groups' in tables else None
    if row:
        value=json.loads(row[0]).get('source_key')
        if value:return value
    row=db.execute('SELECT source_key FROM runtime_sessions WHERE group_id=? AND source_key IS NOT NULL ORDER BY started_at DESC LIMIT 1',(gid,)).fetchone() if 'source_key' in session_columns else None
    return row[0] if row else 'group:'+gid


def reread_allowed(rule, request_id):
    return bool(request_id and rule.get('recovery_request_id')==request_id)


def blocked(db,gid,item,session_id=None,raw=False,source_key=None,recovery_request_id=None):
    scope=source_key or source_for(db,gid,session_id)
    rid=recovery_request_id or item.get('recovery_request_id')
    return any(r['state']!='restored' and not reread_allowed(r,rid) and matches(r,gid,scope,item,raw) for r in rules(db))


def browser_blocks(db,gid,recovery_request_id=None):
    scope=source_for(db,gid)
    return [{k:r.get(k) for k in ('qid_hash','frame_id')} for r in rules(db)
            if r['state']!='restored' and not reread_allowed(r,recovery_request_id) and (r['group_id']==gid or r['source_key']==scope)]


def redact_snapshot(db,value):
    scopes={row[0]:source_for(db,row[0]) for row in db.execute('SELECT DISTINCT group_id FROM runtime_sessions')}
    return _redact(value,[r for r in rules(db) if r['state']!='restored'],scopes=scopes)


def fetch_snapshot(client,config,known_version=''):
    base=config.api_base_url+'/api/v1/collector/deletions'
    headers={'Authorization':'Bearer '+config.token}
    response=client.get(base,params={'known_version':known_version},headers=headers)
    response.raise_for_status();page=response.json()
    if page.get('unchanged'):return None
    version=page['version'];items=list(page['items']);cursor=page.get('next_cursor')
    while cursor:
        response=client.get(base,params={'version':version,'after':cursor},headers=headers)
        response.raise_for_status();page=response.json()
        if page['version']!=version:raise ValueError('DELETION_SNAPSHOT_CHANGED')
        items.extend(page['items']);cursor=page.get('next_cursor')
    # Detect updates during pagination before publishing a complete snapshot to the main loop.
    response=client.get(base,params={'known_version':version},headers=headers)
    response.raise_for_status()
    if not response.json().get('unchanged'):raise ValueError('DELETION_SNAPSHOT_CHANGED')
    return {'version':version,'items':[DeletionRule.model_validate(x).model_dump() for x in items]}


def apply_snapshot(db,snapshot):
    validated=[DeletionRule.model_validate(x).model_dump() for x in snapshot['items']]
    db.execute('BEGIN IMMEDIATE')
    try:
        for rule in validated:
            old=db.execute('SELECT rule_json FROM local_deletions WHERE message_id=?',(rule['message_id'],)).fetchone()
            if old and json.loads(old[0])['change_id']==rule['change_id']:continue
            db.execute('INSERT OR REPLACE INTO local_deletions(message_id,rule_json,cleanup_state,reported) VALUES(?,?,?,0)',
                (rule['message_id'],json.dumps(rule),'DONE' if rule['state']=='restored' else 'PENDING'))
            # Deleting the last message is not a request to initialize the 50-message history again.
            db.execute('INSERT OR IGNORE INTO runtime_meta VALUES(?,?)',
                ('history_initialized:'+rule['group_id'],json.dumps({'count':None,'reason':'EXISTING_DATA','completed_at':iso()})))
        db.execute('INSERT OR REPLACE INTO runtime_meta VALUES(?,?)',('deletions_version',json.dumps(snapshot['version'])))
        db.commit()
    except BaseException:db.rollback();raise


def remove_local_message(db,eid):
    own=not db.in_transaction
    if own:db.execute('BEGIN IMMEDIATE')
    try:
        for table in ('spool_members','outbox','message_aliases','messages'):
            db.execute('DELETE FROM '+table+' WHERE event_id=?',(eid,))
        if own:db.commit()
    except BaseException:
        if own:db.rollback()
        raise


def _redact(value,all_rules,context=None,scopes=None,recovery_request_id=None):
    """Return a JSON copy without blocked bodies; keep identity-only DOM frontiers intact."""
    if isinstance(value,list):return [clean for x in value if (clean:=_redact(x,all_rules,context,scopes,recovery_request_id)) is not None]
    if not isinstance(value,dict):return value
    recovery_request_id=value.get('recovery_request_id') or recovery_request_id
    all_rules=[r for r in all_rules if not reread_allowed(r,recovery_request_id)]
    gid=value.get('group_id') or context
    if not gid and value.get('group_name'):
        candidates={r['group_id'] for r in all_rules if r['group_name']==value['group_name']}
        if len(candidates)==1:gid=next(iter(candidates))
    scope=value.get('source_key') or (scopes or {}).get(gid) or ('group:'+gid if gid else None)
    if 'content_raw' in value and gid and any(matches(r,gid,scope,value,raw='qid' in value) for r in all_rules):return None
    output={}
    for key,item in value.items():
        if key in ('messages','history') and isinstance(item,list) and gid:
            output[key]=[_redact(x,all_rules,gid,scopes,recovery_request_id) for x in item if not isinstance(x,dict) or not any(
                matches(r,gid,scope,x,raw='qid' in x) for r in all_rules)]
        else:output[key]=_redact(item,all_rules,gid,scopes,recovery_request_id)
    if 'messages' in output and isinstance(output.get('diagnostics'),dict):
        output['diagnostics']['text_count']=len(output['messages'])
    return output


def _safe(path,root):
    root=Path(root).resolve();path=Path(path)
    if not path.resolve().is_relative_to(root):raise ValueError('CLEANUP_PATH_OUTSIDE_PROJECT')
    for candidate in (path,*path.parents):
        if candidate==root:break
        if candidate.is_symlink() or candidate.is_junction():raise ValueError('CLEANUP_REPARSE_POINT')
    return path


def _clean_database(db,all_rules):
    tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    db.execute('PRAGMA secure_delete=ON')
    removed=0
    for row in db.execute('SELECT event_id,group_id,payload_json FROM messages').fetchall():
        item=json.loads(row['payload_json'])
        if any(not reread_allowed(r,item.get('recovery_request_id')) and matches(r,row['group_id'],source_for(db,row['group_id']) if 'runtime_sessions' in tables else 'group:'+row['group_id'],item) for r in all_rules):
            remove_local_message(db,row['event_id']);removed+=1
    if 'runtime_buffer' in tables:
        for row in db.execute('SELECT * FROM runtime_buffer').fetchall():
            item=json.loads(row['raw_json'])
            if any(matches(r,row['group_id'],source_for(db,row['group_id'],row['session_id']),item,True) for r in all_rules):
                db.execute('DELETE FROM runtime_buffer WHERE group_id=? AND session_id=? AND identity=?',
                           (row['group_id'],row['session_id'],row['identity']))
    if 'runtime_exports' in tables:
        scopes={row[0]:source_for(db,row[0]) for row in db.execute('SELECT DISTINCT group_id FROM runtime_sessions')}
        for row in db.execute('SELECT * FROM runtime_exports').fetchall():
            original=json.loads(row['snapshot_json']);clean=_redact(original,all_rules,scopes=scopes)
            if clean!=original:db.execute('UPDATE runtime_exports SET snapshot_json=? WHERE file_id=?',(json.dumps(clean),row['file_id']))
    if 'runtime_groups' in tables:
        for row in db.execute('SELECT * FROM runtime_groups').fetchall():
            state=json.loads(row['state_json']);keys=state.get('history_keys')
            if not keys:continue
            scope=source_for(db,row['group_id'])
            kept=[key for key in keys if not any(matches(r,row['group_id'],scope,
                {'qid':key[4:]} if key.startswith('qid:') else {'frame_id':key[6:]},raw=True) for r in all_rules)]
            if kept!=keys:
                state['history_keys']=kept;state['initial_history_count']=len(kept)
                db.execute('UPDATE runtime_groups SET state_json=? WHERE group_id=?',(json.dumps(state),row['group_id']))
    return removed


def cleanup(db,config):
    pending=db.execute("SELECT * FROM local_deletions WHERE cleanup_state IN ('PENDING','ERROR','BACKUP_PENDING') AND json_extract(rule_json,'$.state')!='restored'").fetchall()
    if not pending:return
    retry=db.execute("SELECT value FROM runtime_meta WHERE key='cleanup_next_retry'").fetchone()
    if not any(row['cleanup_state']=='PENDING' for row in pending) and retry and float(retry[0])>time.time():return
    db.execute('INSERT OR REPLACE INTO runtime_meta VALUES(?,?)',('cleanup_next_retry',str(time.time()+30)))
    all_rules=[r for r in rules(db) if r['state']!='restored']
    try:
        _clean_database(db,all_rules)
        scopes={row[0]:source_for(db,row[0]) for row in db.execute('SELECT DISTINCT group_id FROM runtime_sessions')}
        folders=['spool','archive','quarantine','pad_publish','pad','pad_runtime','exports']
        paths=[]
        for name in folders:
            folder=config.root/'data'/name
            if folder.exists():paths.extend(p for p in folder.rglob('*') if p.is_file() and (p.suffix in ('.json','.jsonl','.ndjson','.processing') or p.name.endswith('.json.tmp')))
        raw=config.root/'raw'
        if raw.exists():paths.extend(p for p in raw.rglob('*') if p.is_file() and p.suffix in ('.json','.jsonl','.ndjson'))
        for path in paths:
            path=_safe(path,config.root)
            try:blob=path.read_text(encoding='utf-8-sig')
            except FileNotFoundError:continue  # PAD atomically moved a completed result.
            if path.suffix in ('.jsonl','.ndjson'):
                original=[json.loads(line) for line in blob.splitlines() if line.strip()]
                clean=_redact(original,all_rules,scopes=scopes)
                text='\n'.join(json.dumps(x,ensure_ascii=False) for x in clean)+'\n'
            else:
                try:original=json.loads(blob)
                except ValueError:
                    if any(r.get('frame_id') and r['frame_id'] in blob for r in all_rules):raise ValueError('UNPARSEABLE_MESSAGE_COPY')
                    continue
                clean=_redact(original,all_rules,scopes=scopes);text=json.dumps(clean,ensure_ascii=False)
            if clean!=original:
                old_hash=hashlib.sha256(path.read_bytes()).hexdigest()
                new_hash=hashlib.sha256(text.encode('utf-8')).hexdigest()
                # Persist both hashes before rewriting: recovery accepts only this exact redaction.
                db.execute('INSERT OR IGNORE INTO redacted_files VALUES(?,?,?)',(str(path),old_hash,new_hash))
                atomic_text(path,text)
                db.execute('UPDATE spool_files SET file_hash=? WHERE raw_path=?',(new_hash,str(path)))
        for row in db.execute('SELECT * FROM redacted_files').fetchall():
            path=_safe(row['path'],config.root)
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==row['new_hash']:
                db.execute('UPDATE spool_files SET file_hash=? WHERE raw_path=? AND file_hash=?',(row['new_hash'],str(path),row['old_hash']))
        # SQLite backups can be selectively redacted. Binary Mongo archives require an operator;
        # never silently report those copies as erased, or delete unrelated backup data.
        backup_pending=False
        folder=config.root/'data/backups'
        if folder.exists():
            for path in folder.iterdir():
                if path.suffix in ('.db','.sqlite','.sqlite3'):
                    path=_safe(path,config.root)
                    backup=sqlite3.connect(path,isolation_level=None);backup.row_factory=sqlite3.Row
                    try:
                        if backup.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='message_aliases'").fetchone():
                            _clean_database(backup,all_rules);backup.execute('VACUUM')
                    finally:backup.close()
                elif path.name.endswith('.archive.gz'):backup_pending=True
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)');db.execute('VACUUM')
        state='BACKUP_PENDING' if backup_pending else 'DONE'
        for row in pending:
            db.execute('UPDATE local_deletions SET cleanup_state=?,reported=0 WHERE message_id=?',(state,row['message_id']))
    except (OSError,ValueError,sqlite3.Error):
        for row in pending:db.execute("UPDATE local_deletions SET cleanup_state='ERROR',reported=0 WHERE message_id=?",(row['message_id'],))


def send_ack(db,config,client):
    rows=db.execute('SELECT * FROM local_deletions WHERE reported=0 LIMIT 200').fetchall()
    if not rows:return
    items=[{'message_id':r['message_id'],'change_id':json.loads(r['rule_json'])['change_id'],'state':r['cleanup_state']} for r in rows]
    response=client.post(config.api_base_url+'/api/v1/collector/deletions/ack',json={'items':items},
                         headers={'Authorization':'Bearer '+config.token})
    response.raise_for_status()
    for item in items:
        db.execute('UPDATE local_deletions SET reported=1 WHERE message_id=? AND json_extract(rule_json,\'$.change_id\')=? AND cleanup_state=?',
                   (item['message_id'],item['change_id'],item['state']))
