"""Admin configuration and collector acknowledgement of the managed PAD runtime."""
from uuid import uuid4
from datetime import timedelta
from fastapi import Depends, HTTPException
from pydantic import Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from shared.models import StrictModel, digest, group_name, iso, utcnow
from shared.runtime import GroupSpec, RuntimeConfig, RuntimeReport, RecoverySpec
from .repositories.mongo import public
from .trash import group_options
from shared.deletions import group_source


class GroupCreate(StrictModel):
    display_name: str = Field(min_length=1, max_length=300)
    zalo_group_name: str = Field(min_length=1, max_length=300)
    collector_id: str = Field(min_length=1, max_length=100)
    expected_row_id: str | None = Field(default=None, max_length=512, pattern=r'^group-item-\S+$')


class GroupChange(StrictModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=300)
    zalo_group_name: str | None = Field(default=None, min_length=1, max_length=300)
    collector_id: str | None = Field(default=None, min_length=1, max_length=100)
    expected_row_id: str | None = Field(default=None, max_length=512, pattern=r'^group-item-\S+$')
    tracking_enabled: bool | None = None
    enabled: bool | None = None  # Legacy ingest switch; never used to pause collection.


def fail(status, code):
    raise HTTPException(status, detail=code)


def register_group_routes(app, admin, collector, repo):
    def normalize(values):
        for key in ('display_name', 'zalo_group_name'):
            if key in values:
                values[key] = group_name(values[key])
                if not values[key]:
                    fail(422, 'EMPTY_GROUP_NAME')
        return values

    def require_collector(r, cid):
        if not r.db.collectors.find_one({'collector_id': cid, 'enabled': True}):
            fail(422, 'COLLECTOR_NOT_FOUND')

    @app.get('/api/v1/groups')
    def groups(s=Depends(admin), r=Depends(repo)):
        items = []
        for item in r.db.groups.find({'deleted_at':None}).sort('created_at', 1):
            view = public(item)
            report = item.get('runtime_status') or {}
            age = (utcnow() - report['reported_at']).total_seconds() if report.get('reported_at') else None
            view['runtime_stale'] = age is None or age > 20 or age < -5
            view['message_count']=r.messages.count_documents({'group_id':item['group_id'],'deleted_at':None})
            view['purged_count']=r.db.message_deletions.count_documents({'group_id':item['group_id'],'state':'purged'})
            items.append(view)
        return {'items': items,'options':group_options(r)}

    @app.post('/api/v1/groups', status_code=201)
    def create(data: GroupCreate, s=Depends(admin), r=Depends(repo)):
        values = normalize(data.model_dump(exclude_none=True))
        if 'expected_row_id' in data.model_fields_set:
            values['expected_row_id']=data.expected_row_id
        require_collector(r, values['collector_id'])
        gid = 'group_' + uuid4().hex
        item = {**values, 'group_id': gid, 'enabled': True, 'revision': 1,
                'tracking_enabled': False, 'tracking_session_id': None,
                'verification_request_id': None, 'created_at': utcnow()}
        try:
            r.db.groups.insert_one(item)
        except DuplicateKeyError:
            fail(409,'GROUP_ALREADY_REGISTERED')
        r.db.collectors.update_one({'collector_id': values['collector_id']}, {'$addToSet': {'allowed_group_ids': gid}})
        r.audit(s['username'], 'CREATE_GROUP', gid, values)
        return public(item)

    @app.patch('/api/v1/groups/{gid}')
    def update(gid: str, data: GroupChange, s=Depends(admin), r=Depends(repo)):
        old = r.db.groups.find_one({'group_id': gid,'deleted_at':None})
        if not old:
            fail(404, 'GROUP_NOT_FOUND')
        values = normalize(data.model_dump(exclude_none=True))
        if 'expected_row_id' in data.model_fields_set:
            values['expected_row_id']=data.expected_row_id
        values = {k: v for k, v in values.items() if old.get(k) != v}
        if not values:
            return public(old)
        identity_changed = any(k in values for k in ('zalo_group_name', 'collector_id', 'expected_row_id'))
        if identity_changed and old.get('tracking_enabled'):
            fail(409, 'PAUSE_BEFORE_EDIT')
        if 'collector_id' in values:
            require_collector(r, values['collector_id'])
        if identity_changed:
            if values.get('tracking_enabled'):
                fail(409, 'VERIFY_GROUP_FIRST')
            values.update(verification_request_id=None, runtime_status=None, tracking_session_id=None)
            if 'expected_row_id' not in values:
                values['expected_row_id'] = None
        if values.get('tracking_enabled'):
            # An operator's intent is independent of PAD availability or verification.
            values['tracking_session_id']=old.get('tracking_session_id') or str(uuid4())
        try:
            item = r.db.groups.find_one_and_update({'group_id': gid, 'revision': old['revision'],'deleted_at':None},
                {'$set': {**values, 'updated_at': utcnow()}, '$inc': {'revision': 1}},
                return_document=ReturnDocument.AFTER)
        except DuplicateKeyError:
            fail(409,'GROUP_ALREADY_REGISTERED')
        if not item:
            fail(409, 'CONFIG_CHANGED_RETRY')
        if identity_changed:
            r.db.collectors.update_one({'collector_id': item['collector_id']}, {'$addToSet': {'allowed_group_ids': gid}})
            r.db.recovery_requests.update_many({'group_id':gid,'state':{'$in':['QUEUED','RUNNING']}},
                {'$set':{'state':'ERROR','last_error_code':'GROUP_CONFIGURATION_CHANGED','updated_at':utcnow()}})
        r.audit(s['username'], 'UPDATE_GROUP', gid, values)
        return public(item)

    @app.post('/api/v1/groups/{gid}/verify')
    def verify(gid: str, s=Depends(admin), r=Depends(repo)):
        item = r.db.groups.find_one_and_update({'group_id': gid, 'tracking_enabled': False,'deleted_at':None},
            {'$set': {'verification_request_id': str(uuid4()), 'runtime_status': None, 'updated_at': utcnow()},
             '$inc': {'revision': 1}}, return_document=ReturnDocument.AFTER)
        if not item:
            fail(409, 'PAUSE_BEFORE_VERIFY')
        r.audit(s['username'], 'VERIFY_GROUP', gid)
        return public(item)

    @app.get('/api/v1/collector/config')
    def configuration(c=Depends(collector), r=Depends(repo)):
        specs = []
        for group in r.db.groups.find({'collector_id': c['collector_id'],'deleted_at':None}).sort('group_id', 1):
            values = {k:group[k] for k in GroupSpec.model_fields if k in group}
            values['has_messages'] = r.messages.find_one({'group_id':group['group_id']},{'_id':1}) is not None
            values['source_key']=group_source(group)
            values['history_initialized']=bool(group.get('history_initialized') or values['has_messages'] or
                r.db.message_deletions.find_one({'$or':[{'group_id':group['group_id']},{'source_key':values['source_key']}]}) or
                r.messages.find_one({'source_key':values['source_key']},{'_id':1}))
            specs.append(GroupSpec.model_validate(values))
        identities={g.group_id for g in specs}
        recoveries=[RecoverySpec.model_validate({k:v for k,v in item.items() if k in RecoverySpec.model_fields})
            for item in r.db.recovery_requests.find({'collector_id':c['collector_id'],'group_id':{'$in':list(identities)},
                'state':{'$in':['QUEUED','RUNNING']}}).sort('created_at',1)]
        fingerprint=digest('|'.join(f'{g.group_id}:{g.revision}:{int(g.has_messages)}:{int(g.history_initialized)}:{g.expected_row_id}' for g in specs)
            +'|'+','.join(x.request_id for x in recoveries))
        return RuntimeConfig(collector_id=c['collector_id'], revision=fingerprint, groups=specs,recoveries=recoveries)

    @app.post('/api/v1/collector/runtime-status')
    def report(data: RuntimeReport, c=Depends(collector), r=Depends(repo)):
        if data.collector_id != c['collector_id']:
            fail(403, 'COLLECTOR_ID_MISMATCH')
        accepted = []
        for status in data.groups:
            query = {'group_id': status.group_id, 'collector_id': c['collector_id'], 'revision': status.revision,'deleted_at':None,
                     'tracking_session_id': status.tracking_session_id,
                     'verification_request_id': status.verification_request_id}
            if status.verified and status.observed_row_id and r.db.groups.find_one({
                    'collector_id':c['collector_id'],'expected_row_id':status.observed_row_id,'group_id':{'$ne':status.group_id}}):
                fail(409,'GROUP_ALREADY_REGISTERED')
            values = status.model_dump(mode='python')
            values['reported_at'] = utcnow()
            updates={'runtime_status':values}
            if status.initial_history_count is not None and status.initial_history_reason:
                updates['history_initialized']=True
            result = r.db.groups.update_one(query, {'$set':updates})
            if result.matched_count:
                accepted.append(status.group_id)
                if status.verified and status.observed_row_id:
                    try:
                        r.db.groups.update_one({**query,'expected_row_id':None}, {'$set':{'expected_row_id':status.observed_row_id}})
                    except DuplicateKeyError:
                        r.event('GROUP_ALREADY_REGISTERED',c['collector_id'])
        for recovery in data.recoveries:
            item=r.db.recovery_requests.find_one({'request_id':recovery.request_id,'collector_id':c['collector_id'],
                'state':{'$in':['QUEUED','RUNNING']}})
            if not item:continue
            target_ids={x['message_id'] for x in item['targets']}
            if not set(recovery.found_ids)<=target_ids:fail(422,'INVALID_RECOVERY_REPORT')
            r.db.recovery_requests.update_one({'_id':item['_id'],'state':{'$in':['QUEUED','RUNNING']}},
                {'$set':{**recovery.model_dump(exclude={'request_id'}),'updated_at':utcnow()}})
        r.db.collectors.update_one({'_id': c['_id']}, {'$set': {
            'runtime': {'config_revision': data.config_revision, 'pad_state': data.pad_state,
                        'last_pad_at': data.last_pad_at, 'reported_at': utcnow(),'next_run_at':data.next_run_at,
                        'schedule_seconds':data.schedule_seconds,'launcher_error':data.launcher_error}}})
        return {'accepted_group_ids': accepted, 'server_time': iso()}
