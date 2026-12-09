"""Explicit, identity-scoped rereads. No deleted message body is kept here."""
from uuid import uuid4
from datetime import timedelta
from bson import ObjectId
from fastapi import Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError
from shared.models import utcnow
from shared.deletions import DeletionRule, group_source, matches
from .repositories.mongo import public
from .trash import Selection, bump


def recovery_view(r, item):
    view=public(item)
    received=set(item.get('received_ids',[]))
    view['received_count']=len(received)
    view['target_count']=len(item['targets'])
    if item.get('state')=='SCANNED':
        found=set(item.get('found_ids',[]))
        view['state']='COMPLETED' if len(received)==len(item['targets']) else 'SENDING' if found-received else 'PARTIAL'
    return view


def recovery_grant(r, payload, collector_id):
    rid=payload.get('recovery_request_id')
    if not rid:return None
    request=r.db.recovery_requests.find_one({'request_id':rid,'collector_id':collector_id,'group_id':payload['group_id']})
    if not request:return None
    group=r.db.groups.find_one({'group_id':payload['group_id'],'collector_id':collector_id,'deleted_at':None,
        'zalo_group_name':request['zalo_group_name']})
    if not group or request.get('last_error_code')=='GROUP_CONFIGURATION_CHANGED':return None
    if request.get('expected_row_id') and group.get('expected_row_id')!=request['expected_row_id']:return None
    for target in request['targets']:
        if not matches(target,payload['group_id'],request['source_key'],payload):continue
        receipt=r.db.message_deletions.find_one({'_id':ObjectId(target['message_id']),
            'recovery_request_id':rid,'$or':[
                {'change_id':target['change_id'],'state':{'$in':['purged','restored']}},
                {'recovery_granted_change_id':target['change_id'],'state':'restored'}]})
        if receipt:return receipt
    return None


def register_recovery_routes(app, admin, collector, repo):
    def expire_preparing(r):
        r.db.recovery_requests.update_many({'state':'PREPARING','created_at':{'$lt':utcnow()-timedelta(minutes=5)}},
            {'$set':{'state':'ERROR','last_error_code':'RECOVERY_PREPARATION_TIMEOUT'}})

    @app.get('/api/v1/groups/{gid}/recovery-candidates')
    def candidates(gid:str,page:int=Query(1,ge=1),page_size:int=Query(25,ge=1,le=100),s=Depends(admin),r=Depends(repo)):
        group=r.db.groups.find_one({'group_id':gid,'deleted_at':None})
        if not group:raise HTTPException(404,detail='GROUP_NOT_FOUND')
        query={'state':'purged','group_id':gid}
        return {'items':[public(x) for x in r.db.message_deletions.find(query).sort('updated_at',-1).skip((page-1)*page_size).limit(page_size)],
                'total':r.db.message_deletions.count_documents(query),'page':page,'page_size':page_size}

    @app.get('/api/v1/groups/{gid}/recoveries')
    def requests(gid:str,s=Depends(admin),r=Depends(repo)):
        expire_preparing(r)
        return {'items':[recovery_view(r,x) for x in r.db.recovery_requests.find({'group_id':gid}).sort('created_at',-1).limit(20)]}

    @app.post('/api/v1/groups/{gid}/recoveries',status_code=201)
    def create(gid:str,data:Selection,s=Depends(admin),r=Depends(repo)):
        expire_preparing(r)
        group=r.db.groups.find_one({'group_id':gid,'deleted_at':None})
        if not group:raise HTTPException(404,detail='GROUP_NOT_FOUND')
        pending=r.db.recovery_requests.find({'group_id':gid,'state':{'$in':['QUEUED','RUNNING','SCANNED']}})
        if any(x['state'] in ('QUEUED','RUNNING') or set(x.get('found_ids',[]))-set(x.get('received_ids',[])) for x in pending):
            raise HTTPException(409,detail='RECOVERY_ALREADY_PENDING')
        ids=list(dict.fromkeys(data.ids))
        if any(not ObjectId.is_valid(x) for x in ids):raise HTTPException(422,detail='INVALID_MESSAGE_ID')
        receipts=list(r.db.message_deletions.find({'_id':{'$in':[ObjectId(x) for x in ids]},'group_id':gid,'state':'purged'}))
        if len(receipts)!=len(ids) or any(not (x.get('qid_hash') or x.get('frame_id')) for x in receipts):
            raise HTTPException(409,detail='RECOVERY_SELECTION_CHANGED')
        rid=uuid4().hex;targets=[]
        request=dict(request_id=rid,group_id=gid,collector_id=group['collector_id'],source_key=group_source(group),
            zalo_group_name=group['zalo_group_name'],expected_row_id=group.get('expected_row_id'),revision=group['revision'],
            targets=[],state='PREPARING',found_ids=[],received_ids=[],created_at=utcnow(),created_by=s['username'])
        try:r.db.recovery_requests.insert_one(request)
        except DuplicateKeyError:raise HTTPException(409,detail='RECOVERY_ALREADY_PENDING')
        try:
            for item in receipts:
                change=uuid4().hex
                result=r.db.message_deletions.update_one({'_id':item['_id'],'change_id':item['change_id'],'state':'purged'},
                    {'$set':{'recovery_request_id':rid,'change_id':change,'updated_at':utcnow()}})
                if not result.matched_count:raise HTTPException(409,detail='RECOVERY_SELECTION_CHANGED')
                targets.append(DeletionRule.model_validate({k:v for k,v in {**item,'change_id':change,'recovery_request_id':rid}.items()
                    if k in DeletionRule.model_fields}).model_dump())
            request.update(targets=targets,state='QUEUED')
            if not r.db.groups.find_one({'group_id':gid,'revision':group['revision'],'deleted_at':None}):
                raise HTTPException(409,detail='CONFIG_CHANGED_RETRY')
            r.db.recovery_requests.update_one({'request_id':rid},{'$set':{'targets':targets,'state':'QUEUED'}})
        except Exception:
            r.db.recovery_requests.update_one({'request_id':rid},{'$set':{'state':'ERROR','last_error_code':'RECOVERY_SELECTION_CHANGED'}})
            raise
        finally:bump(r)
        r.audit(s['username'],'REQUEST_MESSAGE_RECOVERY',gid,{'request_id':rid,'message_ids':ids})
        return recovery_view(r,request)
