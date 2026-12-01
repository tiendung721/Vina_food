import json
from uuid import uuid4
from shared.models import compatible,iso,digest

class IdentityConflict(Exception): pass

def put(db,message):
    data=message.model_dump(mode="json")
    aliases=[(key,data[key]) for key in ("qid_hash","frame_id") if data.get(key)]
    ids=set()
    for key,value in aliases:
        row=db.execute("SELECT event_id FROM message_aliases WHERE group_id=? AND identity_kind=? AND identity_value=?",
            (data["group_id"],key,value)).fetchone()
        if row: ids.add(row["event_id"])
    if len(ids)>1: raise IdentityConflict("IDENTITY_CONFLICT")
    if ids:
        eid=next(iter(ids)); stored=db.execute("SELECT * FROM messages WHERE event_id=?",(eid,)).fetchone()
        existing=json.loads(stored['payload_json'])
        if stored['purged_at'] and stored['content_hash']!=digest(data['content_raw']):raise IdentityConflict('CONTENT_CHANGED')
        comparable={**existing,'content_raw':data['content_raw']} if stored['purged_at'] else existing
        error=compatible(comparable,data)
        if error: raise IdentityConflict(error)
        for key,value in aliases:
            db.execute("INSERT OR IGNORE INTO message_aliases VALUES(?,?,?,?)",(data["group_id"],key,value,eid))
            if not existing.get(key): existing[key]=value
        db.execute("UPDATE messages SET payload_json=?,qid_hash=?,frame_id=? WHERE event_id=?",
            (json.dumps(existing,ensure_ascii=False),existing.get("qid_hash"),existing.get("frame_id"),eid))
        return eid,False
    eid=str(uuid4());data["event_id"]=eid
    db.execute("INSERT INTO messages(event_id,group_id,frame_id,qid_hash,payload_json,created_at,content_hash) VALUES(?,?,?,?,?,?,?)",(eid,data["group_id"],data.get("frame_id"),data.get("qid_hash"),
        json.dumps(data,ensure_ascii=False),iso(),digest(data['content_raw'])))
    for key,value in aliases:
        db.execute("INSERT INTO message_aliases VALUES(?,?,?,?)",(data["group_id"],key,value,eid))
    db.execute("INSERT INTO outbox(event_id,status) VALUES(?,'PENDING')",(eid,))
    return eid,True
