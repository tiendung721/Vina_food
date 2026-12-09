"""Recoverable deletion, permanent deletion and content-free collector cleanup receipts."""
from uuid import uuid4
from typing import Literal
from bson import ObjectId
from fastapi import Depends, HTTPException, Query, Request
from pydantic import Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from shared.models import StrictModel, utcnow, digest
from shared.deletions import DeletionRule, group_source
from .repositories.mongo import public


class Selection(StrictModel):
    ids: list[str] = Field(min_length=1,max_length=100)


class CleanupItem(StrictModel):
    message_id: str = Field(pattern=r'^[0-9a-f]{24}$')
    change_id: str = Field(min_length=1,max_length=100)
    state: Literal['PENDING','DONE','ERROR','BACKUP_PENDING']


class CleanupAck(StrictModel):
    items: list[CleanupItem] = Field(max_length=200)


def fail(status, code):
    raise HTTPException(status,detail=code)


def bump(r):
    r.db.trash_state.update_one({'_id':'version'},{'$set':{'version':uuid4().hex}},upsert=True)


def group_options(r):
    options={g['group_id']:{'group_id':g['group_id'],'display_name':g['display_name']+(' [đã xóa]' if g.get('deleted_at') else '')}
             for g in r.db.groups.find()}
    for item in r.messages.aggregate([{'$group':{'_id':'$group_id','name':{'$first':'$group_name'}}}]):
        if item['_id'] not in options:
            options[item['_id']]={'group_id':item['_id'],'display_name':item['name']+' [đã xóa]'}
    return list(options.values())


def deletion_receipt(r, message, state):
    group=r.db.groups.find_one({'group_id':message['group_id']}) or r.db.deleted_groups.find_one({'group_id':message['group_id']})
    scope=message.get('source_key') or (group.get('source_key') or group_source(group) if group else 'group:'+message['group_id'])
    values=dict(message_id=str(message['_id']),group_id=message['group_id'],group_name=message['group_name'],
                source_key=scope,event_id=message['event_id'],qid_hash=message.get('qid_hash'),frame_id=message.get('frame_id'),
                state=state,change_id=uuid4().hex,recovery_request_id=None)
    query={'_id':message['_id']}
    revision=message.get('deletion_revision',0)
    query['$or']=[{'operation_revision':{'$lt':revision}},{'operation_revision':{'$exists':False}}]
    if state!='purged':query['state']={'$ne':'purged'}
    try:
        r.db.message_deletions.update_one(query,{'$set':{**values,'operation_revision':revision,'updated_at':utcnow()}},upsert=True)
    except DuplicateKeyError:
        pass  # A newer operation, especially permanent deletion, wins over a late writer.


def suppressed(r, payload, scope):
    aliases=[{'event_id':str(payload['event_id'])}]
    namespace={'$or':[{'group_id':payload['group_id']},{'source_key':scope}]}
    for key in ('qid_hash','frame_id'):
        if payload.get(key):aliases.append({'$and':[namespace,{key:payload[key]}]})
    query={'state':{'$in':['trashed','purged']},'$or':aliases}
    if payload.get('recovery_request_id'):
        query['recovery_request_id']={'$ne':payload['recovery_request_id']}
    return r.db.message_deletions.find_one(query)


def register_trash_routes(app, admin, collector, repo, filters):
    def ids(data):
        unique=list(dict.fromkeys(data.ids))
        if any(not ObjectId.is_valid(value) for value in unique):fail(422,'INVALID_MESSAGE_ID')
        return [ObjectId(value) for value in unique]

    def page_items(collection,query,page,size):
        return {'items':[public(x) for x in collection.find(query).sort([('deleted_at',-1),('_id',-1)]).skip((page-1)*size).limit(size)],
                'total':collection.count_documents(query),'page':page,'page_size':size}

    @app.post('/api/v1/messages/trash')
    def trash_messages(data:Selection,s=Depends(admin),r=Depends(repo)):
        changed=[]
        for mid in ids(data):
            message=r.messages.find_one_and_update({'_id':mid,'deleted_at':None},
                {'$set':{'deleted_at':utcnow(),'deleted_by':s['username']},'$inc':{'deletion_revision':1}},return_document=ReturnDocument.AFTER)
            if message:
                deletion_receipt(r,message,'trashed');changed.append(str(mid))
        if changed:bump(r)
        r.audit(s['username'],'TRASH_MESSAGES',details={'ids':changed,'count':len(changed)})
        return {'changed':len(changed),'ids':changed}

    @app.get('/api/v1/trash/messages')
    def deleted_messages(request:Request,page:int=Query(1,ge=1,le=10000),page_size:int=Query(25,ge=1,le=100),s=Depends(admin),r=Depends(repo)):
        query,_=filters(request)
        query['deleted_at']={'$ne':None}
        return page_items(r.messages,query,page,page_size)

    @app.post('/api/v1/trash/messages/restore')
    def restore_messages(data:Selection,s=Depends(admin),r=Depends(repo)):
        changed=[]
        for mid in ids(data):
            message=r.messages.find_one_and_update({'_id':mid,'deleted_at':{'$ne':None},'permanent_deleting':{'$ne':True}},
                {'$unset':{'deleted_at':'','deleted_by':''},'$inc':{'deletion_revision':1}},return_document=ReturnDocument.AFTER)
            if message:
                deletion_receipt(r,message,'restored');changed.append(str(mid))
        if changed:bump(r)
        r.audit(s['username'],'RESTORE_MESSAGES',details={'ids':changed,'count':len(changed)})
        return {'changed':len(changed),'ids':changed}

    @app.post('/api/v1/trash/messages/purge')
    def purge_messages(data:Selection,s=Depends(admin),r=Depends(repo)):
        changed=[]
        for mid in ids(data):
            message=r.messages.find_one_and_update({'_id':mid,'deleted_at':{'$ne':None}},
                {'$set':{'permanent_deleting':True},'$inc':{'deletion_revision':1}},return_document=ReturnDocument.AFTER)
            if message:
                deletion_receipt(r,message,'purged')
                r.messages.delete_one({'_id':mid,'permanent_deleting':True})
                changed.append(str(mid))
        if changed:bump(r)
        r.audit(s['username'],'PURGE_MESSAGES',details={'ids':changed,'count':len(changed)})
        return {'changed':len(changed),'ids':changed,'local_cleanup_pending':bool(changed)}

    @app.post('/api/v1/groups/{gid}/trash')
    def trash_group(gid:str,s=Depends(admin),r=Depends(repo)):
        group=r.db.groups.find_one_and_update({'group_id':gid,'deleted_at':None},
            {'$set':{'deleted_at':utcnow(),'deleted_by':s['username'],'tracking_enabled':False,'runtime_status':None},
             '$inc':{'revision':1}},return_document=ReturnDocument.AFTER)
        if not group:fail(404,'GROUP_NOT_FOUND')
        r.audit(s['username'],'TRASH_GROUP',gid,{'messages_retained':True})
        return {'ok':True,'messages_retained':True}

    @app.get('/api/v1/trash/groups')
    def deleted_groups(page:int=Query(1,ge=1,le=10000),page_size:int=Query(25,ge=1,le=100),s=Depends(admin),r=Depends(repo)):
        return page_items(r.db.groups,{'deleted_at':{'$ne':None}},page,page_size)

    @app.post('/api/v1/trash/groups/restore')
    def restore_groups(data:Selection,s=Depends(admin),r=Depends(repo)):
        changed=[]
        for gid in dict.fromkeys(data.ids):
            group=r.db.groups.find_one_and_update({'group_id':gid,'deleted_at':{'$ne':None},'permanent_deleting':{'$ne':True}},
                {'$unset':{'deleted_at':'','deleted_by':''},'$set':{'tracking_enabled':False,'tracking_session_id':None,
                    'verification_request_id':str(uuid4()),'runtime_status':None},'$inc':{'revision':1}},return_document=ReturnDocument.AFTER)
            if group:changed.append(gid)
        r.audit(s['username'],'RESTORE_GROUPS',details={'ids':changed,'count':len(changed)})
        return {'changed':len(changed),'ids':changed}

    @app.post('/api/v1/trash/groups/purge')
    def purge_groups(data:Selection,s=Depends(admin),r=Depends(repo)):
        changed=[]
        for gid in dict.fromkeys(data.ids):
            group=r.db.groups.find_one_and_update({'group_id':gid,'deleted_at':{'$ne':None}},
                {'$set':{'permanent_deleting':True}},return_document=ReturnDocument.AFTER)
            if group:
                r.db.deleted_groups.update_one({'group_id':gid},{'$set':{
                    'group_id':gid,'source_key':group_source(group),'collector_id':group['collector_id'],
                    'deleted_at':group['deleted_at'],'purged_at':utcnow()}},upsert=True)
                r.db.groups.delete_one({'_id':group['_id'],'permanent_deleting':True});changed.append(gid)
        r.audit(s['username'],'PURGE_GROUPS',details={'ids':changed,'count':len(changed),'messages_retained':True})
        return {'changed':len(changed),'ids':changed,'messages_retained':True}

    def cleanup_scopes(r,c):
        gids=set(c['allowed_group_ids'])
        groups=list(r.db.groups.find({'collector_id':c['collector_id']}))+list(r.db.deleted_groups.find({'collector_id':c['collector_id']}))
        gids.update(g['group_id'] for g in groups)
        sources=[g.get('source_key') or group_source(g) for g in groups]
        return {'$or':[{'group_id':{'$in':list(gids)}},{'source_key':{'$in':sources}}]}

    @app.get('/api/v1/collector/deletions')
    def deletions(known_version:str='',version:str='',after:str='',limit:int=Query(200,ge=1,le=500),c=Depends(collector),r=Depends(repo)):
        stamp=(r.db.trash_state.find_one({'_id':'version'}) or {}).get('version','0')
        if version and version!=stamp:fail(409,'DELETION_SNAPSHOT_CHANGED')
        if known_version==stamp:return {'version':stamp,'unchanged':True,'items':[],'next_cursor':None}
        query=cleanup_scopes(r,c)
        if after:
            if not ObjectId.is_valid(after):fail(422,'INVALID_CURSOR')
            query={'$and':[query,{'_id':{'$gt':ObjectId(after)}}]}
        records=list(r.db.message_deletions.find(query).sort('_id',1).limit(limit+1))
        items=[DeletionRule.model_validate({k:x[k] for k in DeletionRule.model_fields if k in x}).model_dump() for x in records[:limit]]
        return {'version':stamp,'unchanged':False,'items':items,
                'next_cursor':str(records[limit-1]['_id']) if len(records)>limit else None}

    @app.post('/api/v1/collector/deletions/ack')
    def cleanup_ack(data:CleanupAck,c=Depends(collector),r=Depends(repo)):
        accepted=0
        for item in data.items:
            query={'$and':[cleanup_scopes(r,c),{'_id':ObjectId(item.message_id),'change_id':item.change_id}]}
            result=r.db.message_deletions.update_one(query,{'$set':{
                'cleanup.'+digest(c['collector_id']):{'change_id':item.change_id,'state':item.state,'reported_at':utcnow()}}})
            accepted+=result.matched_count
        return {'accepted':accepted}

    @app.get('/api/v1/trash/cleanup')
    def cleanup_status(s=Depends(admin),r=Depends(repo)):
        pending=[];backups=errors=0
        for row in r.db.message_deletions.find({'state':'purged'}):
            owners=list(r.db.collectors.find({'allowed_group_ids':row['group_id']},{'collector_id':1}))
            states=row.get('cleanup') or {}
            if not owners or any(states.get(digest(owner['collector_id']),{}).get('change_id')!=row['change_id'] or
                   states.get(digest(owner['collector_id']),{}).get('state')!='DONE' for owner in owners):
                pending.append(row['message_id'])
                current=[v.get('state') for v in states.values() if v.get('change_id')==row['change_id']]
                backups+=int('BACKUP_PENDING' in current);errors+=int('ERROR' in current)
        return {'pending_count':len(pending),'backup_pending_count':backups,'error_count':errors}
