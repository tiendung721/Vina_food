import json,time,random
from shared.models import iso

def claim(db,limit=50):
    now=time.time()
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("UPDATE outbox SET status='RETRY',lease_until=NULL WHERE status='SENDING' AND lease_until<=?",(now,))
        rows=db.execute("""SELECT m.payload_json,o.attempts FROM outbox o JOIN messages m USING(event_id)
            WHERE o.status IN ('PENDING','RETRY') AND o.next_retry_at<=? ORDER BY m.created_at LIMIT ?""",(now,limit)).fetchall()
        messages=[json.loads(r["payload_json"]) for r in rows]
        for data in messages:
            db.execute("UPDATE outbox SET status='SENDING',attempts=attempts+1,lease_until=? WHERE event_id=?",
                       (now+180,data["event_id"]))
        db.commit();return messages
    except BaseException: db.rollback();raise

def finish(db,eid,status,error=None,server_id=None,delay=None):
    if status=="ACKED":
        db.execute("UPDATE outbox SET status=?,last_error_code=NULL,server_message_id=?,acked_at=?,lease_until=NULL WHERE event_id=?",
                   (status,server_id,iso(),eid))
    else:
        row=db.execute("SELECT attempts FROM outbox WHERE event_id=?",(eid,)).fetchone()
        wait=delay if delay is not None else min(300,2**min(row[0],8))+random.random()
        db.execute("UPDATE outbox SET status=?,last_error_code=?,next_retry_at=?,lease_until=NULL WHERE event_id=?",
                   (status,error,time.time()+wait,eid))
