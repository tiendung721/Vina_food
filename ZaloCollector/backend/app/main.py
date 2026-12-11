from __future__ import annotations
import hmac, json, re, secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from bson import ObjectId
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import Field, ValidationError
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError
from shared.models import Batch, Heartbeat, Message, StrictModel, digest, group_name, iso, normalize, utcnow
from .config import Settings
from .repositories.mongo import Repository, public
from .group_management import register_group_routes
from .trash import register_trash_routes
from .recovery import register_recovery_routes
from .search import Search, SearchUnavailable, query_body
from .search_routes import register_search_routes, require_search_ready

class Login(StrictModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=512)
class PasswordChange(StrictModel):
    current_password: str = Field(max_length=512)
    new_password: str = Field(min_length=14, max_length=512)

def fail(status, code):
    raise HTTPException(status, detail=code)

def create_app(settings=None):
    settings = settings or Settings()
    @asynccontextmanager
    async def lifespan(app):
        settings.validate()
        r = Repository(settings)
        r.initialize()
        app.state.repo = r
        app.state.search = Search(settings) if settings.search_enabled else None
        yield
        if app.state.search: app.state.search.close()
        r.client.close()
    app = FastAPI(title="Vinafood Zalo Collector", version="2.0.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json")
    def error(request, status, code):
        return JSONResponse({"error": {"code": code, "message": code,
            "request_id": getattr(request.state, "request_id", None)}}, status_code=status)
    @app.middleware("http")
    async def guard(request, call_next):
        request.state.request_id = str(uuid4())
        if request.method in {"POST", "PATCH", "PUT"}:
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 2*1024*1024:
                    return error(request, 413, "REQUEST_TOO_LARGE")
            request._body = bytes(body)
        if request.method not in {"GET","HEAD","OPTIONS"} and "/collector/" not in request.url.path:
            origin = request.headers.get("origin")
            if origin and origin.rstrip("/") != settings.base_url:
                return error(request, 403, "ORIGIN_NOT_ALLOWED")
        try:
            response = await call_next(request)
        except PyMongoError:
            response = error(request, 503, "DATABASE_UNAVAILABLE")
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        return response
    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(request, exc.status_code, str(exc.detail))
    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return error(request, 422, "INVALID_SCHEMA")
    @app.exception_handler(SearchUnavailable)
    async def search_error(request, exc):
        return error(request, 503, "SEARCH_UNAVAILABLE")
    def repo(request: Request):
        return request.app.state.repo
    def admin(request: Request, r=Depends(repo)):
        token = request.cookies.get("vinafood_session", "")
        s = r.db.sessions.find_one({"token_hash": digest(token), "expires_at":{"$gt":utcnow()}, "revoked_at":None}) if token else None
        if not s: fail(401,"AUTH_REQUIRED")
        if request.method not in {"GET","HEAD","OPTIONS"} and not hmac.compare_digest(
                request.headers.get("X-CSRF-Token",""),s["csrf_token"]):
            fail(403,"CSRF_REQUIRED")
        return s
    def rate(r, key, maximum, seconds):
        bucket = int(utcnow().timestamp())//seconds
        record = r.db.login_limits.find_one_and_update({"_id":key+":"+str(bucket)},
            {"$inc":{"count":1},"$setOnInsert":{"expires_at":utcnow()+timedelta(seconds=seconds*2)}},
            upsert=True, return_document=ReturnDocument.AFTER)
        if record["count"] > maximum: fail(429,"RATE_LIMITED")
    def collector(request: Request, r=Depends(repo)):
        auth = request.headers.get("authorization","")
        if not auth.startswith("Bearer ") or len(auth)>1024: fail(401,"COLLECTOR_UNAUTHORIZED")
        token_hash = digest(auth[7:])
        c = r.db.collectors.find_one({"token_hash":token_hash,"enabled":True})
        if not c or not hmac.compare_digest(c["token_hash"],token_hash): fail(401,"COLLECTOR_UNAUTHORIZED")
        rate(r,"collector:"+c["collector_id"],240,60)
        return c
    def allowed(r,c,gid):
        group=r.db.groups.find_one({'group_id':gid,'enabled':True}) or r.db.deleted_groups.find_one({'group_id':gid})
        return bool(group and (group.get('collector_id')==c['collector_id'] or gid in c['allowed_group_ids']))
    register_group_routes(app, admin, collector, repo)
    register_recovery_routes(app, admin, collector, repo)
    register_search_routes(app, admin, repo, settings)
    @app.get("/health/live")
    def live(): return {"status":"live"}
    @app.get("/health/ready")
    def ready(r=Depends(repo)):
        r.client.admin.command("ping")
        return {"status":"ready"}
    @app.post("/api/v1/auth/login")
    def login(data: Login, request: Request, response: Response, r=Depends(repo)):
        rate(r,"login:"+digest(request.client.host if request.client else "unknown"),10,900)
        user = r.db.admin_users.find_one({"username":data.username})
        fallback = user or r.db.admin_users.find_one({})
        try: valid = PasswordHasher().verify(fallback["password_hash"],data.password)
        except VerificationError: valid = False
        if not valid or not user:
            r.audit("anonymous","LOGIN_FAILED")
            fail(401,"INVALID_CREDENTIALS")
        token,csrf = secrets.token_urlsafe(48),secrets.token_urlsafe(32)
        r.db.sessions.insert_one({"token_hash":digest(token),"csrf_token":csrf,"username":user["username"],
            "expires_at":utcnow()+timedelta(hours=settings.session_hours),"revoked_at":None})
        response.set_cookie("vinafood_session",token,httponly=True,secure=settings.cookie_secure,
            samesite="strict",max_age=settings.session_hours*3600,path="/")
        r.audit(user["username"],"LOGIN")
        return {"username":user["username"],"csrf_token":csrf}
    @app.get("/api/v1/auth/me")
    def me(s=Depends(admin)): return {"username":s["username"],"csrf_token":s["csrf_token"]}
    @app.post("/api/v1/auth/logout")
    def logout(response: Response,s=Depends(admin),r=Depends(repo)):
        r.db.sessions.update_one({"_id":s["_id"]},{"$set":{"revoked_at":utcnow()}})
        response.delete_cookie("vinafood_session",path="/")
        r.audit(s["username"],"LOGOUT")
        return {"ok":True}
    @app.post("/api/v1/auth/change-password")
    def password(data: PasswordChange,s=Depends(admin),r=Depends(repo)):
        user=r.db.admin_users.find_one({"username":s["username"]})
        try: PasswordHasher().verify(user["password_hash"],data.current_password)
        except VerificationError: fail(400,"CURRENT_PASSWORD_INVALID")
        r.db.admin_users.update_one({"_id":user["_id"]},{"$set":{"password_hash":PasswordHasher().hash(data.new_password)}})
        r.db.sessions.update_many({"username":s["username"],"_id":{"$ne":s["_id"]}},{"$set":{"revoked_at":utcnow()}})
        r.audit(s["username"],"CHANGE_PASSWORD")
        return {"ok":True}
    @app.post("/api/v1/collector/messages/batch")
    def ingest(data: Batch,c=Depends(collector),r=Depends(repo)):
        if data.collector_id != c["collector_id"]: fail(403,"COLLECTOR_ID_MISMATCH")
        results=[]
        for index,raw in enumerate(data.messages):
            eid=None
            try: eid=str(UUID(str(raw.get("event_id")))) if isinstance(raw,dict) else None
            except (ValueError,TypeError): pass
            out={"item_index":index,"event_id":eid,"server_message_id":None,"error_code":None,"retryable":False}
            try: message=Message.model_validate(raw)
            except ValidationError:
                out.update(status="rejected",error_code="INVALID_MESSAGE");results.append(out);continue
            if not allowed(r,c,message.group_id):
                out.update(status="rejected",error_code="GROUP_NOT_ALLOWED");results.append(out);continue
            try:
                status,mid,code,retry=r.ingest(message,c["collector_id"])
                out.update(status=status,server_message_id=mid,error_code=code,retryable=retry)
                if code and status!='deleted': r.event(code,c["collector_id"])
            except PyMongoError: out.update(status="retry",error_code="DATABASE_UNAVAILABLE",retryable=True)
            results.append(out)
        return {"schema_version":1,"batch_id":str(data.batch_id),"results":results}
    @app.post("/api/v1/collector/heartbeat")
    def heartbeat(data: Heartbeat,c=Depends(collector),r=Depends(repo)):
        if data.collector_id!=c["collector_id"] or data.group_id not in c["allowed_group_ids"]: fail(403,"GROUP_NOT_ALLOWED")
        body=data.model_dump(mode="python"); events=body.pop("events")
        r.db.collectors.update_one({"_id":c["_id"]},{"$set":{"heartbeat":body,"last_heartbeat_at":utcnow()}})
        for e in events: r.event(e["code"],c["collector_id"],c["collector_id"]+":"+e["event_id"],e["severity"])
        return {"ok":True,"server_time":iso()}
    def filters(request):
        p=request.query_params; q={'deleted_at':None}
        if p.get('search_mode','all') not in ('all','phrase','literal'): fail(422,'INVALID_SEARCH_MODE')
        for key in ("group_id","collector_id"):
            if p.get(key):
                if len(p[key])>100: fail(422,"INVALID_FILTER")
                q[key]=p[key]
        for name,key in (("q","content_normalized"),("sender","sender_name")):
            if p.get(name):
                if len(p[name])>200: fail(422,"SEARCH_TOO_LONG")
                q[key]={"$regex":re.escape(normalize(p[name])),"$options":"i"}
        tf=p.get("time_field","received_at")
        if tf not in {"received_at","collected_at","last_collected_at","sent_at_candidate"}: fail(422,"INVALID_TIME_FIELD")
        bounds={}
        for name,op in (("date_from","$gte"),("date_to","$lt")):
            if p.get(name):
                try:
                    v=datetime.fromisoformat(p[name].replace("Z","+00:00"))
                    if not v.tzinfo: raise ValueError()
                    bounds[op]=v.astimezone(timezone.utc)
                except ValueError: fail(422,"INVALID_DATE")
        if len(bounds)==2 and bounds["$gte"]>=bounds["$lt"]: fail(422,"INVALID_DATE_RANGE")
        if bounds: q[tf]=bounds
        return q,tf
    register_trash_routes(app,admin,collector,repo,filters)
    def use_search(request):
        return bool(settings.search_enabled and request.query_params.get('search_mode')!='literal'
                    and (request.query_params.get('q') or request.query_params.get('sender')))
    def search_sort(sort):
        field=sort.lstrip('-'); direction='desc' if sort.startswith('-') else 'asc'
        if field=='sender_name': field='sender_name.keyword'
        return [{field:{'order':direction,'missing':'_last'}},{'message_id':direction}]
    def search_rows(request,r,q,sort,page,page_size):
        require_search_ready(r)
        if page*page_size>10000: fail(422,'SEARCH_PAGE_LIMIT')
        result=request.app.state.search.find(query_body(q,request.query_params),search_sort(sort),page_size,(page-1)*page_size)
        hits=result['hits']['hits']
        ids=[ObjectId(hit['_id']) for hit in hits if ObjectId.is_valid(hit['_id'])]
        # Resolve current Mongo state so a delayed index cannot expose deleted text.
        rows={str(row['_id']):public(row) for row in r.messages.find({'_id':{'$in':ids},'deleted_at':None,'permanent_deleting':{'$ne':True}})}
        return {'items':[rows[hit['_id']] for hit in hits if hit['_id'] in rows],
                'total':result['hits']['total']['value'],'page':page,'page_size':page_size,
                'search_engine':'elasticsearch','total_is_eventual':True}
    @app.get("/api/v1/messages")
    def messages(request: Request,page:int=Query(1,ge=1,le=10000),page_size:int=Query(25,ge=1,le=100),
                 s=Depends(admin),r=Depends(repo)):
        q,_=filters(request); sort=request.query_params.get("sort","-last_collected_at")
        if sort.lstrip("-") not in {"received_at","collected_at","last_collected_at","sent_at_candidate","sender_name"}: fail(422,"INVALID_SORT")
        if use_search(request): return search_rows(request,r,q,sort,page,page_size)
        direction=-1 if sort.startswith("-") else 1
        cursor=r.messages.find(q).sort([(sort.lstrip("-"),direction),("_id",direction)]).skip((page-1)*page_size).limit(page_size).max_time_ms(5000)
        return {"items":[public(v) for v in cursor],"total":r.messages.count_documents(q,maxTimeMS=5000),"page":page,"page_size":page_size}
    @app.get("/api/v1/messages/export")
    def export(request: Request,limit:int=Query(10000,ge=1,le=10000),s=Depends(admin),r=Depends(repo)):
        if use_search(request):
            q,_=filters(request); require_search_ready(r)
            search=request.app.state.search
            result=search.aggregate(query_body(q,request.query_params),{})
            total=result['hits']['total']['value']
            r.audit(s['username'],'EXPORT_MESSAGES',details={'limit':limit,'matching_count':total,'engine':'elasticsearch'})
            pit=search.request('POST','/'+search.alias+'/_pit',params={'keep_alive':'1m'})['id']
            def search_stream():
                nonlocal pit
                after=None; emitted=0
                try:
                    while emitted<limit:
                        result=search.find(query_body(q,request.query_params),search_sort('-received_at'),min(100,limit-emitted),after=after,pit=pit)
                        pit=result.get('pit_id',pit); hits=result['hits']['hits']
                        if not hits:break
                        ids=[ObjectId(h['_id']) for h in hits if ObjectId.is_valid(h['_id'])]
                        rows={str(row['_id']):row for row in r.messages.find({'_id':{'$in':ids},'deleted_at':None,'permanent_deleting':{'$ne':True}})}
                        for hit in hits:
                            if hit['_id'] in rows:
                                emitted+=1
                                yield json.dumps(public(rows[hit['_id']]),ensure_ascii=False,default=lambda v:iso(v))+'\n'
                        after=hits[-1]['sort']
                finally:
                    search.request('DELETE','/_pit',json={'id':pit})
            return StreamingResponse(search_stream(),media_type='application/x-ndjson',headers={
                'Content-Disposition':'attachment; filename="vinafood-messages.jsonl"',
                'X-Export-Limit':str(limit),'X-Matching-Count':str(total)})
        q,_=filters(request); total=r.messages.count_documents(q,maxTimeMS=5000)
        r.audit(s["username"],"EXPORT_MESSAGES",details={"limit":limit,"matching_count":total})
        def stream():
            cursor=r.messages.find(q).sort([("received_at",-1),("_id",-1)]).limit(limit).max_time_ms(10000)
            try:
                for item in cursor: yield json.dumps(public(item),ensure_ascii=False,default=lambda v:iso(v))+"\n"
            finally: cursor.close()
        return StreamingResponse(stream(),media_type="application/x-ndjson",headers={
            "Content-Disposition":'attachment; filename="vinafood-messages.jsonl"',
            "X-Export-Limit":str(limit),"X-Matching-Count":str(total)})
    @app.get("/api/v1/messages/{mid}")
    def message(mid:str,s=Depends(admin),r=Depends(repo)):
        if not ObjectId.is_valid(mid): fail(404,"MESSAGE_NOT_FOUND")
        item=r.messages.find_one({"_id":ObjectId(mid),'deleted_at':None})
        if not item: fail(404,"MESSAGE_NOT_FOUND")
        return public(item)
    @app.get("/api/v1/statistics/overview")
    def overview(request: Request,s=Depends(admin),r=Depends(repo)):
        q,tf=filters(request)
        today=utcnow().astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).replace(hour=0,minute=0,second=0,microsecond=0)
        if use_search(request):
            require_search_ready(r)
            result=request.app.state.search.aggregate(query_body(q,request.query_params),{
                'today':{'filter':{'range':{tf:{'gte':iso(today),'lt':iso(today+timedelta(days=1))}}}},
                'missing_time':{'missing':{'field':tf}}})
            return {'total':result['hits']['total']['value'],'today':result['aggregations']['today']['doc_count'],
                    'missing_time':result['aggregations']['missing_time']['doc_count'],'time_field':tf,'updated_at':iso()}
        return {"total":r.messages.count_documents(q,maxTimeMS=5000),
            "today":r.messages.count_documents({"$and":[q,{tf:{"$gte":today,"$lt":today+timedelta(days=1)}}]},maxTimeMS=5000),
            "missing_time":r.messages.count_documents({"$and":[q,{tf:None}]},maxTimeMS=5000),
            "time_field":tf,"updated_at":iso()}
    @app.get("/api/v1/statistics/timeline")
    def timeline(request: Request,s=Depends(admin),r=Depends(repo)):
        q,tf=filters(request)
        if tf not in q: q[tf]={"$gte":utcnow()-timedelta(days=30)}
        if use_search(request):
            require_search_ready(r)
            result=request.app.state.search.aggregate(query_body(q,request.query_params),{'timeline':{'date_histogram':{
                'field':tf,'calendar_interval':'day','time_zone':'Asia/Ho_Chi_Minh','format':'yyyy-MM-dd','min_doc_count':1}}})
            return {'items':[{'date':x['key_as_string'],'count':x['doc_count']} for x in result['aggregations']['timeline']['buckets'][:366]],
                    'time_field':tf,'max_buckets':366}
        data=list(r.messages.aggregate([{"$match":q},{"$group":{"_id":{"$dateToString":{
            "format":"%Y-%m-%d","date":"$"+tf,"timezone":"Asia/Ho_Chi_Minh"}},"count":{"$sum":1}}},
            {"$sort":{"_id":1}},{"$limit":366}],maxTimeMS=5000))
        return {"items":[{"date":x["_id"],"count":x["count"]} for x in data],"time_field":tf,"max_buckets":366}
    @app.get("/api/v1/collectors")
    def collectors(s=Depends(admin),r=Depends(repo)):
        result=[]
        for item in r.db.collectors.find().limit(100):
            d=public(item);hb=item.get("heartbeat") or {}
            age=(utcnow()-item["last_heartbeat_at"]).total_seconds() if item.get("last_heartbeat_at") else None
            scan=(utcnow()-hb["last_scan_at"]).total_seconds() if hb.get("last_scan_at") else None
            if age is None: status="NEVER_SEEN"
            elif age>90: status="OFFLINE"
            elif age>45: status="STALE"
            elif (not item.get("enabled") or hb.get("agent_state")!="RUNNING" or hb.get("pad_state")!="RUNNING"
                or not hb.get("group_verified") or scan is None or scan < -30 or scan>30 or hb.get("last_error_code")
                or not allowed(r,item,hb.get("group_id"))): status="DEGRADED"
            else: status="HEALTHY"
            runtime = item.get('runtime')
            if runtime:
                runtime_age = (utcnow()-runtime['reported_at']).total_seconds()
                if runtime_age > 45: status = 'STALE' if runtime_age <= 90 else 'OFFLINE'
                elif runtime.get('pad_state') not in ('RUNNING','WAITING'): status = 'DEGRADED'
                else:
                    active = list(r.db.groups.find({'collector_id': item['collector_id'], 'tracking_enabled': True}))
                    def healthy(g):
                        st = g.get('runtime_status') or {}
                        if (st.get('revision')!=g['revision'] or st.get('possible_gap') or st.get('last_error_code')
                                or (st.get('oldest_pending_seconds') or 0)>runtime.get('schedule_seconds',120)+60):return False
                        if st.get('state') in ('STARTING','VERIFYING','BACKFILLING') and runtime.get('pad_state')=='RUNNING':
                            last_pad=runtime.get('last_pad_at')
                            return bool(last_pad and -5<=(utcnow()-last_pad).total_seconds()<=60)
                        return (st.get('state') in ('TRACKING','WAITING')
                            and st.get('last_scan_at') and -5 <= (utcnow()-st['last_scan_at']).total_seconds() <= runtime.get('schedule_seconds',120)+60
                            )
                    status = 'READY' if not active else 'HEALTHY' if all(healthy(g) for g in active) else 'DEGRADED'
                d['tracking_group_count'] = r.db.groups.count_documents({'collector_id':item['collector_id'],'tracking_enabled':True})
                scans=[g.get('runtime_status',{}).get('last_scan_at') for g in r.db.groups.find({'collector_id':item['collector_id']}) if g.get('runtime_status')]
                d['runtime']['last_scan_at']=max((v for v in scans if v),default=None)
            d.update(status=status,heartbeat_age_seconds=age);result.append(d)
        return {"items":result}
    @app.post("/api/v1/collectors/{cid}/rotate-token")
    def rotate(cid:str,s=Depends(admin),r=Depends(repo)):
        token=secrets.token_urlsafe(48)
        change=r.db.collectors.update_one({"collector_id":cid},{"$set":{"token_hash":digest(token),"rotated_at":utcnow()}})
        if not change.matched_count: fail(404,"COLLECTOR_NOT_FOUND")
        r.audit(s["username"],"ROTATE_COLLECTOR_TOKEN",cid)
        return {"token":token,"notice":"Shown once. Update Windows Agent secret."}
    @app.get("/api/v1/system/events")
    def events(request:Request,page:int=Query(1,ge=1,le=10000),code:str|None=Query(None,max_length=100),
               severity:str|None=Query(None,pattern="^(info|warning|error)$"),s=Depends(admin),r=Depends(repo)):
        q={k:v for k,v in {"code":code,"severity":severity}.items() if v}
        dates,tf=filters(request)
        if tf in dates:q['created_at']=dates[tf]
        return {"items":[public(v) for v in r.db.system_events.find(q).sort([("created_at",-1),("_id",-1)]).skip((page-1)*50).limit(50)],
            "total":r.db.system_events.count_documents(q)}
    @app.get("/api/v1/audit-logs")
    def audit(request:Request,page:int=Query(1,ge=1,le=10000),actor:str|None=Query(None,max_length=100),
              action:str|None=Query(None,max_length=100),s=Depends(admin),r=Depends(repo)):
        q={k:v for k,v in {"actor":actor,"action":action}.items() if v}
        dates,tf=filters(request)
        if tf in dates:q['created_at']=dates[tf]
        return {"items":[public(v) for v in r.db.audit_logs.find(q).sort([("created_at",-1),("_id",-1)]).skip((page-1)*50).limit(50)],
            "total":r.db.audit_logs.count_documents(q)}
    return app

app=create_app()

