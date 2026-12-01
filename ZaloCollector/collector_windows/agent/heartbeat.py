import json
import httpx
from shared.models import iso,Heartbeat
from . import __version__

def send(db,config,last_error=None,client=None):
    try: health=json.loads((config.root/"data/collector_health.json").read_text(encoding="utf-8-sig"))
    except (OSError,ValueError): health={}
    counts={r["status"]:r["n"] for r in db.execute("SELECT status,count(*) n FROM outbox GROUP BY status")}
    events=db.execute("SELECT id,reason,created_at FROM diagnostic_items WHERE reported=0 ORDER BY id LIMIT 20").fetchall()
    body={"schema_version":1,"collector_id":config.collector_id,"agent_version":__version__,"agent_state":"RUNNING",
        "pad_state":health.get("state","NOT_STARTED"),"group_id":config.group_id,
        "group_verified":health.get("group_verified",False),"last_scan_at":health.get("last_scan_at"),
        "last_ingest_at":db.execute("SELECT max(acked_at) FROM outbox").fetchone()[0],
        "outbox_pending":sum(counts.get(k,0) for k in ("PENDING","SENDING","RETRY")),
        "outbox_dead_letter":counts.get("DEAD_LETTER",0),
        "diagnostic_count":db.execute("SELECT count(*) FROM diagnostic_items").fetchone()[0],
        "possible_gap":bool(health.get("possible_gap",False)),"last_error_code":last_error or health.get("error_code"),
        "sent_at":iso(),"events":[{"event_id":str(e["id"]),"code":e["reason"],"severity":"warning",
                                  "occurred_at":e["created_at"]} for e in events]}
    try: body=Heartbeat.model_validate(body).model_dump(mode="json")
    except ValueError:
        return {"error":"INVALID_PAD_HEALTH"}
    def post(c):
        try:
            response=c.post(config.api_base_url+"/api/v1/collector/heartbeat",json=body,
                            headers={"Authorization":"Bearer "+config.token})
            if response.status_code==200:
                db.executemany("UPDATE diagnostic_items SET reported=1 WHERE id=?",[(e["id"],) for e in events])
                return {"ok":True}
            return {"error":"HEARTBEAT_HTTP_"+str(response.status_code)}
        except httpx.HTTPError:return {"error":"NETWORK_ERROR"}
    if client:return post(client)
    with httpx.Client(timeout=config.request_timeout_seconds,follow_redirects=False) as c:return post(c)
