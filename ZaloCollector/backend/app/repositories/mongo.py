from bson import ObjectId
from uuid import uuid4
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern
from shared.models import compatible, digest, utcnow, observation_time
from argon2 import PasswordHasher

class Repository:
    def __init__(self, settings):
        self.settings = settings
        self.client = MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=5000, tz_aware=True)
        self.db = self.client.get_database(settings.mongo_db, write_concern=WriteConcern(w=1, j=True))
        self.messages = self.db.messages

    def initialize(self):
        self.client.admin.command("ping")
        self.messages.create_index("event_id", unique=True)
        for key in ("qid_hash", "frame_id"):
            self.messages.create_index([("group_id", 1), (key, 1)], unique=True,
                partialFilterExpression={key: {"$type": "string"}})
        self.messages.create_index([("group_id", 1), ("received_at", -1), ("_id", -1)])
        self.messages.create_index([("group_id", 1), ("sent_at_candidate", -1), ("_id", -1)])
        self.messages.update_many({"last_collected_at":{"$exists":False}},
            [{"$set":{"last_collected_at":{"$ifNull":["$collected_at","$received_at"]}}}])
        self.messages.create_index([("last_collected_at", -1), ("_id", -1)])
        self.messages.create_index([("group_id", 1), ("last_collected_at", -1), ("_id", -1)])
        for collection, key in (("groups", "group_id"), ("collectors", "collector_id"), ("admin_users", "username")):
            self.db[collection].create_index(key, unique=True)
        self.db.sessions.create_index("token_hash", unique=True)
        self.db.sessions.create_index("expires_at", expireAfterSeconds=0)
        self.db.login_limits.create_index("expires_at", expireAfterSeconds=0)
        self.db.system_events.create_index("event_id", unique=True)
        self.db.system_events.create_index([("created_at", -1), ("_id", -1)])
        self.db.audit_logs.create_index([("created_at", -1), ("_id", -1)])
        now = utcnow()
        s = self.settings
        if not self.db.deleted_groups.find_one({'group_id':s.group_id}):
            self.db.groups.update_one({"group_id": s.group_id}, {"$setOnInsert": {
                "group_id": s.group_id, "display_name": s.group_name, "enabled": True, "revision": 1, "created_at": now}}, upsert=True)
        self.db.collectors.update_one({"collector_id": s.collector_id}, {"$setOnInsert": {
            "collector_id": s.collector_id, "token_hash": digest(s.collector_token), "enabled": True,
            "allowed_group_ids": [s.group_id], "created_at": now}}, upsert=True)
        # Additive migration: preserve historical names, ingest switches, messages and queued uploads.
        for g in self.db.groups.find({'collector_id': {'$exists': False}}):
            owner = self.db.collectors.find_one({'allowed_group_ids': g['group_id']})
            if owner:
                self.db.groups.update_one({'_id': g['_id'], 'collector_id': {'$exists': False}}, {'$set': {
                    'collector_id': owner['collector_id'],
                    'zalo_group_name': s.group_name if g['group_id'] == s.group_id else g['display_name'],
                    'tracking_enabled': False, 'tracking_session_id': None,
                    'verification_request_id': None, 'expected_row_id': None}})
        self.db.groups.create_index('collector_id')
        self.db.groups.create_index([('collector_id',1),('expected_row_id',1)],unique=True,
            partialFilterExpression={'expected_row_id':{'$type':'string'}})
        from shared.deletions import group_source
        for group in self.db.groups.find():
            if group.get('expected_row_id'):
                self.messages.update_many({'group_id':group['group_id'],'source_key':{'$exists':False}},
                                          {'$set':{'source_key':group_source(group)}})
        self.messages.create_index([('deleted_at',1),('group_id',1)])
        self.db.deleted_groups.create_index('group_id',unique=True)
        self.db.message_deletions.create_index([('group_id',1),('state',1)])
        self.db.message_deletions.create_index([('source_key',1),('qid_hash',1)])
        self.db.message_deletions.create_index([('source_key',1),('frame_id',1)])
        self.db.message_deletions.create_index('event_id')
        self.db.recovery_requests.create_index('request_id',unique=True)
        self.db.recovery_requests.create_index([('collector_id',1),('state',1)])
        self.db.recovery_requests.create_index('group_id',unique=True,name='one_active_recovery_per_group',
            partialFilterExpression={'state':{'$in':['PREPARING','QUEUED','RUNNING']}})
        self.db.admin_users.update_one({"username": s.admin_username}, {"$setOnInsert": {
            "username": s.admin_username, "password_hash": PasswordHasher().hash(s.admin_password),
            "created_at": now}}, upsert=True)

    def audit(self, actor, action, object_id=None, details=None):
        self.db.audit_logs.insert_one({"actor": actor, "action": action, "object_id": object_id,
            "details": details or {}, "created_at": utcnow()})

    def event(self, code, collector_id=None, event_id=None, severity="warning"):
        from uuid import uuid4
        self.db.system_events.update_one({"event_id": event_id or str(uuid4())},
            {"$setOnInsert": {"code": code, "collector_id": collector_id,
             "severity": severity, "created_at": utcnow()}}, upsert=True)

    def ingest(self, message, collector_id):
        from ..recovery import recovery_grant
        from ..trash import bump
        grant=recovery_grant(self,message.model_dump(mode='python'),collector_id) if message.recovery_request_id else None
        if message.recovery_request_id and not grant:
            return 'deleted',None,'RECOVERY_NOT_AUTHORIZED',False
        result=self._ingest(message,collector_id)
        if grant and result[0] in ('accepted','duplicate'):
            values={'state':'restored','updated_at':utcnow()}
            transitioned=grant['state']!='restored'
            if transitioned:
                values.update(change_id=uuid4().hex,recovery_granted_change_id=grant['change_id'])
            changed=self.db.message_deletions.update_one({'_id':grant['_id'],'change_id':grant['change_id'],
                'recovery_request_id':message.recovery_request_id}, {'$set':values})
            if changed.matched_count:
                self.db.recovery_requests.update_one({'request_id':message.recovery_request_id},
                    {'$addToSet':{'received_ids':grant['message_id']}})
                if transitioned:bump(self)
            else:
                self.messages.delete_one({'_id':ObjectId(result[1]),'recovery_request_id':message.recovery_request_id})
                return 'deleted',None,'RECOVERY_NOT_AUTHORIZED',False
        return result

    def _ingest(self, message, collector_id):
        from shared.deletions import group_source
        from ..trash import suppressed
        payload = message.model_dump(mode="python")
        payload["event_id"] = str(message.event_id)
        group=self.db.groups.find_one({'group_id':payload['group_id']}) or self.db.deleted_groups.find_one({'group_id':payload['group_id']})
        scope=(group.get('source_key') or group_source(group)) if group else 'group:'+payload['group_id']
        payload['source_key']=scope
        if group and group.get('deleted_at') and message.collected_at>group['deleted_at']:
            return 'deleted',None,'GROUP_DELETED',False
        if suppressed(self,payload,scope):return 'deleted',None,'MESSAGE_DELETED',False
        aliases = [{"event_id": payload["event_id"]}]
        for key in ("qid_hash", "frame_id"):
            if payload.get(key):
                aliases.append({"group_id": payload["group_id"], key: payload[key]})
        for _ in range(3):
            found = list(self.messages.find({"$or": aliases}).limit(3))
            if len(found) > 1:
                return "rejected", None, "IDENTITY_CONFLICT", False
            if found:
                existing = found[0]
                if existing.get('deleted_at') or suppressed(self,payload,scope):
                    return 'deleted',None,'MESSAGE_DELETED',False
                error = compatible(existing, payload)
                if error:
                    return "rejected", None, error, False
                # Preserve first-observation data; only enrich identity and advance last seen.
                additions = {key: payload[key] for key in ("qid_hash", "frame_id")
                             if payload.get(key) and not existing.get(key)}
                if additions:
                    try:
                        self.messages.update_one({"_id": existing["_id"], **{k: None for k in additions}},
                            {"$set": {**additions, "updated_at": utcnow()}})
                        latest = self.messages.find_one({'_id': existing['_id']})
                        if latest is None or latest.get('deleted_at'):
                            return 'deleted',None,'MESSAGE_DELETED',False
                        error = compatible(latest, payload)
                        if error:
                            return 'rejected', None, error, False
                    except DuplicateKeyError:
                        return "rejected", None, "IDENTITY_CONFLICT", False
                observed=max(observation_time(existing),observation_time(payload))
                self.messages.update_one({"_id":existing["_id"],"$or":[
                    {"last_collected_at":{"$lt":observed}}, {"last_collected_at":{"$exists":False}}]},
                    {"$max":{"last_collected_at":observed},"$set":{"updated_at":utcnow()}})
                return "duplicate", str(existing["_id"]), None, False
            now = utcnow()
            try:
                result = self.messages.insert_one({**payload, "collector_id": collector_id,
                    "received_at": now, "created_at": now, "updated_at": now})
                deleted=suppressed(self,payload,scope)
                if deleted:
                    if deleted['state']=='purged':self.messages.delete_one({'_id':result.inserted_id})
                    else:self.messages.update_one({'_id':result.inserted_id},{'$set':{'deleted_at':deleted['updated_at'],'deleted_by':'collector_replay'}})
                    return 'deleted',None,'MESSAGE_DELETED',False
                return "accepted", str(result.inserted_id), None, False
            except DuplicateKeyError:
                continue
        return "retry", None, "CONCURRENT_WRITE", True

def public(document):
    if document is None:
        return None
    result = {}
    for key, value in document.items():
        if key in {"token_hash", "password_hash", "csrf_token"}:
            continue
        if key == "_id":
            result["id"] = str(value)
        elif isinstance(value, ObjectId):
            result[key] = str(value)
        elif isinstance(value, dict):
            result[key] = public(value)
        elif isinstance(value, list):
            result[key] = [public(v) if isinstance(v, dict) else v for v in value]
        else:
            result[key] = value
    return result
