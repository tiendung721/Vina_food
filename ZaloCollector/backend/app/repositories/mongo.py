from bson import ObjectId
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
        self.db.groups.update_one({"group_id": s.group_id}, {"$setOnInsert": {
            "group_id": s.group_id, "display_name": s.group_name, "enabled": True, "revision": 1, "created_at": now}}, upsert=True)
        self.db.collectors.update_one({"collector_id": s.collector_id}, {"$setOnInsert": {
            "collector_id": s.collector_id, "token_hash": digest(s.collector_token), "enabled": True,
            "allowed_group_ids": [s.group_id], "created_at": now}}, upsert=True)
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
        payload = message.model_dump(mode="python")
        payload["event_id"] = str(message.event_id)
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
