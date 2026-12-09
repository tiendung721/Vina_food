import json
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from uuid import uuid4
import httpx
from .outbox import claim,finish
from .deletions import remove_local_message

def retry_after(value):
    try: return max(0,min(3600,float(value)))
    except (ValueError,TypeError):
        try: return max(0,min(3600,(parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds()))
        except (ValueError,TypeError,OverflowError): return None

def upload(db,config,messages,client):
    if not messages:return {"sent":0}
    bid=str(uuid4()); body={"schema_version":1,"collector_id":config.collector_id,"batch_id":bid,"messages":messages}
    encoded=json.dumps(body,ensure_ascii=False).encode()
    if len(encoded)>1900000 and len(messages)>1:
        mid=len(messages)//2
        return {"sent":upload(db,config,messages[:mid],client)["sent"]+upload(db,config,messages[mid:],client)["sent"]}
    try:
        response=client.post(config.api_base_url+"/api/v1/collector/messages/batch",
            content=encoded,headers={"Authorization":"Bearer "+config.token,"Content-Type":"application/json"})
    except httpx.HTTPError:
        for m in messages:finish(db,m["event_id"],"RETRY","NETWORK_ERROR")
        return {"sent":0,"error":"NETWORK_ERROR"}
    if response.status_code==413 and len(messages)>1:
        mid=len(messages)//2
        return {"sent":upload(db,config,messages[:mid],client)["sent"]+upload(db,config,messages[mid:],client)["sent"]}
    if response.status_code!=200:
        code="API_UNAUTHORIZED" if response.status_code in (401,403) else "HTTP_"+str(response.status_code)
        permanent=response.status_code in (400,413,422)
        delay=300 if response.status_code in (401,403) else retry_after(response.headers.get("Retry-After"))
        for m in messages:finish(db,m["event_id"],"DEAD_LETTER" if permanent else "RETRY",code,delay=delay)
        return {"sent":0,"error":code}
    try:
        result=response.json()
        if result.get("schema_version")!=1 or result.get("batch_id")!=bid or not isinstance(result.get("results"),list):
            raise ValueError()
        by_index={}
        for item in result["results"]:
            idx=item.get("item_index")
            if type(idx) is not int or idx in by_index or not 0<=idx<len(messages): raise ValueError()
            by_index[idx]=item
    except (ValueError,AttributeError,TypeError):
        for m in messages:finish(db,m["event_id"],"RETRY","INVALID_ACK")
        return {"sent":0,"error":"INVALID_ACK"}
    sent=0
    for index,m in enumerate(messages):
        ack=by_index.get(index,{})
        if ack.get("event_id")!=m["event_id"]:
            finish(db,m["event_id"],"RETRY","MISSING_ACK");continue
        status=ack.get("status")
        if status in ("accepted","duplicate") and isinstance(ack.get("server_message_id"),str) and ack["server_message_id"]:
            finish(db,m["event_id"],"ACKED",server_id=ack["server_message_id"],
                   observed_at=m.get('last_collected_at') or m['collected_at']);sent+=1
        elif status=='deleted' and ack.get('error_code') in ('MESSAGE_DELETED','GROUP_DELETED'):
            remove_local_message(db,m['event_id'])
        elif status=="rejected" and ack.get("retryable") is False:
            code=ack.get("error_code") or "REJECTED"
            finish(db,m["event_id"],"RETRY" if code=="GROUP_NOT_ALLOWED" else "DEAD_LETTER",code,delay=300)
        else:finish(db,m["event_id"],"RETRY",ack.get("error_code") or "INVALID_ACK")
    return {"sent":sent}

def sync_once(db,config,client=None):
    if not config.token:return {"sent":0,"error":"TOKEN_MISSING"}
    paused=db.execute("SELECT 1 FROM outbox WHERE last_error_code='API_UNAUTHORIZED' AND next_retry_at>strftime('%s','now') LIMIT 1").fetchone()
    if paused:return {"sent":0,"error":"API_UNAUTHORIZED"}
    messages=claim(db,config.batch_size)
    if client:return upload(db,config,messages,client)
    with httpx.Client(timeout=config.request_timeout_seconds,follow_redirects=False) as c:
        return upload(db,config,messages,c)
