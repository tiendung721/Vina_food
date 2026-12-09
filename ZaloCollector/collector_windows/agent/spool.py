import hashlib,json,os
from datetime import datetime
from pathlib import Path
from pydantic import ValidationError
from shared.models import Snapshot,payload_from_raw,group_name,iso
from .identity import put,IdentityConflict
from .deletions import blocked,redact_snapshot
from .runtime_io import atomic_text

def process_file(db,config,path):
    path=Path(path)
    blob=path.read_bytes()
    file_hash=hashlib.sha256(blob).hexdigest()
    try:
        if len(blob)>16*1024*1024: raise ValueError("SPOOL_TOO_LARGE")
        snap=Snapshot.model_validate_json(blob.decode("utf-8-sig"))
        if snap.tracking_session_id:
            session=db.execute('SELECT * FROM runtime_sessions WHERE session_id=? AND group_id=?',
                               (snap.tracking_session_id,snap.group_id)).fetchone()
            authorized=bool(session and snap.config_revision is not None
                and group_name(session['group_name'])==group_name(snap.group_name)
                and snap.collected_at>=datetime.fromisoformat(session['started_at'].replace('Z','+00:00')))
        else:
            authorized=(snap.group_id==config.group_id and group_name(snap.group_name)==group_name(config.group_name))
        if snap.collector_id!=config.collector_id or not authorized or not snap.group_verified:
            raise ValueError("GROUP_UNVERIFIED")
    except (ValidationError,ValueError,UnicodeError) as exc:
        target=config.root/"data/quarantine"/(path.stem+"_"+file_hash[:12]+".json")
        reason=str(exc) if str(exc) in {'GROUP_UNVERIFIED','SPOOL_TOO_LARGE'} else 'INVALID_SPOOL'
        db.execute("INSERT INTO diagnostic_items(reason,raw_ref,created_at) VALUES(?,?,?)",(reason,str(target),iso()))
        os.replace(path,target)
        return {"accepted":0,"diagnostics":1}
    fid=f"{snap.collector_id}:{snap.run_id}:{snap.sequence}"
    previous=db.execute("SELECT * FROM spool_files WHERE file_id=?",(fid,)).fetchone()
    clean=redact_snapshot(db,json.loads(blob.decode('utf-8-sig')))
    if clean!=json.loads(blob.decode('utf-8-sig')):
        text=json.dumps(clean,ensure_ascii=False)
        clean_hash=hashlib.sha256(text.encode('utf-8')).hexdigest()
        if previous and previous['file_hash']==file_hash:
            db.execute('INSERT OR IGNORE INTO redacted_files VALUES(?,?,?)',(str(path),file_hash,clean_hash))
            db.execute('UPDATE spool_files SET file_hash=? WHERE file_id=?',(clean_hash,fid))
            previous=db.execute('SELECT * FROM spool_files WHERE file_id=?',(fid,)).fetchone()
        atomic_text(path,text);file_hash=clean_hash
        snap=Snapshot.model_validate(clean)
    if previous and previous["file_hash"]!=file_hash:
        target=config.root/"data/quarantine"/(path.stem+"_"+file_hash[:12]+".json")
        db.execute("INSERT INTO diagnostic_items(reason,raw_ref,created_at) VALUES(?,?,?)",("SPOOL_CONFLICT",str(target),iso()))
        os.replace(path,target);return {"accepted":0,"diagnostics":1}
    if previous:
        target=Path(previous["raw_path"]) if previous['raw_path'] else config.root/'data/archive'/(path.stem+'_'+file_hash[:12]+'.json')
        os.replace(path,target)
        if not previous['raw_path']:
            db.execute('UPDATE spool_files SET raw_path=?,processed_at=? WHERE file_id=?',(str(target),iso(),fid))
        return {"accepted":0,"replayed":True}
    counts={"accepted":0,"duplicate":0,"diagnostics":0}
    target=config.root/"data/archive"/(path.stem+"_"+file_hash[:12]+".json")
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("INSERT INTO spool_files VALUES(?,?,?,?,?,?)",(fid,file_hash,"PROCESSING",iso(),str(target),"{}"))
        for index,raw in enumerate(snap.messages):
            try:
                message=payload_from_raw(snap,raw)
                if blocked(db,snap.group_id,message.model_dump(mode='json'),snap.tracking_session_id):continue
                eid,created=put(db,message)
                db.execute("INSERT OR IGNORE INTO spool_members VALUES(?,?)",(fid,eid))
                counts["accepted" if created else "duplicate"]+=1
            except (ValidationError,ValueError,IdentityConflict) as exc:
                reason=str(exc) if isinstance(exc,IdentityConflict) else "INVALID_MESSAGE"
                if isinstance(raw,dict) and not raw.get('qid') and not raw.get('frame_id'):reason='MISSING_IDENTITY'
                db.execute("INSERT INTO diagnostic_items(reason,raw_ref,created_at) VALUES(?,?,?)",
                    (reason,str(target)+"#"+str(index),iso()))
                counts["diagnostics"]+=1
        if counts["diagnostics"]:
            new_target=config.root/"data/quarantine"/target.name
            db.execute("UPDATE diagnostic_items SET raw_ref=replace(raw_ref,?,?) WHERE raw_ref LIKE ?",
                       (str(target),str(new_target),str(target)+"%"))
            target=new_target
        db.execute("UPDATE spool_files SET status=?,raw_path=?,counts=? WHERE file_id=?",
            ("PARTIAL" if counts["diagnostics"] else "DONE",str(target),json.dumps(counts),fid))
        db.execute("INSERT OR REPLACE INTO collector_state VALUES(?,?,?,?,?,?)",
            (snap.group_id,iso(snap.collected_at),None,snap.sequence,int(snap.diagnostics.possible_gap),iso()))
        db.commit()
    except BaseException:
        db.rollback();raise
    os.replace(path,target)
    return counts

def ingest_once(db,config):
    totals={"accepted":0,"duplicate":0,"diagnostics":0,"files":0,"locked":0}
    for path in sorted((config.root/"data/spool").glob("*.json")):
        try:
            counts=process_file(db,config,path)
            totals["files"]+=1
            for key in ("accepted","duplicate","diagnostics"):totals[key]+=counts.get(key,0)
        except OSError:
            totals["locked"]+=1
    return totals
