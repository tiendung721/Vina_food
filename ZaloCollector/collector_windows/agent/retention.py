"""Explicit, bounded cleanup of ACKed local raw. Identity receipts remain for deduplication."""
import json
from datetime import timedelta
from pathlib import Path
from shared.models import utcnow,iso

def cleanup(db,config,apply=False):
    cutoff=iso(utcnow()-timedelta(days=config.local_acked_retention_days))
    files=db.execute("""SELECT * FROM spool_files s WHERE s.status='DONE' AND s.processed_at<?
        AND NOT EXISTS(SELECT 1 FROM spool_members sm JOIN outbox o USING(event_id)
            WHERE sm.file_id=s.file_id AND (o.status!='ACKED' OR o.acked_at IS NULL OR o.acked_at>=?))""",
        (cutoff,cutoff)).fetchall()
    messages=db.execute("""SELECT m.* FROM messages m JOIN outbox o USING(event_id)
        WHERE m.purged_at IS NULL AND o.status='ACKED' AND o.acked_at<?
        AND NOT EXISTS(SELECT 1 FROM spool_members sm JOIN spool_files s USING(file_id)
            WHERE sm.event_id=m.event_id AND (s.status!='DONE' OR s.processed_at>=?))""",(cutoff,cutoff)).fetchall()
    archive=(config.root/"data/archive").resolve()
    safe_files=[]
    for row in files:
        if row["raw_path"]:
            path=Path(row["raw_path"]).resolve()
            if not path.is_relative_to(archive) or path==archive:
                raise RuntimeError("CLEANUP_PATH_OUTSIDE_ARCHIVE")
            safe_files.append((row["file_id"],path))
    result={"apply":apply,"eligible_files":len(safe_files),"eligible_raw_messages":len(messages),
            "retention_days":config.local_acked_retention_days}
    if not apply:return result
    # Caller holds the sole Agent writer lock. ACK/pending state cannot change underneath cleanup.
    for fid,path in safe_files:
        path.unlink(missing_ok=True)
        db.execute("UPDATE spool_files SET raw_path=NULL WHERE file_id=?",(fid,))
    db.execute("BEGIN IMMEDIATE")
    try:
        for row in messages:
            old=json.loads(row["payload_json"])
            receipt={key:old.get(key) for key in ("event_id","group_id","frame_id","qid_hash","identity_quality","collected_at","last_collected_at")}
            db.execute("UPDATE messages SET payload_json=?,purged_at=? WHERE event_id=?",
                (json.dumps(receipt),iso(),row["event_id"]))
        db.commit()
    except BaseException:db.rollback();raise
    return result
