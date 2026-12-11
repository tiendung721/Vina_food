"""Single ordered CDC consumer. Checkpoint only after all Elasticsearch writes succeed."""
import logging
import os
import time
from pymongo import MongoClient
from pymongo.errors import OperationFailure
from shared.models import utcnow
from .config import Settings
from .search import Search, projection
from .kibana_setup import provision

log = logging.getLogger("search-worker")
STATE_ID = "messages-v1"
PROJECTION_VERSION = 1


def apply_ids(db, search, ids):
    unique = list(dict.fromkeys(ids))
    rows = {row["_id"]: row for row in db.messages.find({"_id": {"$in": unique}})}
    search.bulk([(mid, projection(rows.get(mid))) for mid in unique])


def reconcile(db, search):
    """Full recovery also removes orphaned index entries after lost CDC history."""
    pending = []
    for row in db.messages.find().batch_size(50):
        pending.append((row["_id"], projection(row)))
        if len(pending) >= 50:
            search.bulk(pending); pending.clear()
    search.bulk(pending)
    search.request("POST", "/" + search.index + "/_refresh")
    pit = search.request("POST", "/" + search.index + "/_pit", params={"keep_alive": "1m"})["id"]
    try:
        after = None
        while True:
            result = search.find({"match_all": {}}, [{"_shard_doc": "asc"}], size=100, after=after, pit=pit)
            pit = result.get("pit_id", pit)
            hits = result["hits"]["hits"]
            if not hits: break
            from bson import ObjectId
            apply_ids(db, search, [ObjectId(hit["_id"]) for hit in hits])
            after = hits[-1]["sort"]
    finally:
        search.request("DELETE", "/_pit", json={"id": pit})


def consume(db, search, once=False):
    search.initialize()
    index_uuid = search.request("GET", "/" + search.index + "/_settings")[search.index]["settings"]["index"]["uuid"]
    state = db.search_state.find_one({"_id": STATE_ID}) or {}
    token = state.get("resume_token") if (state.get("index_uuid") == index_uuid and
            state.get("projection_version") == PROJECTION_VERSION) else None
    args = {"max_await_time_ms": 1000, "batch_size": 100}
    if token: args["resume_after"] = token
    else:
        args["start_at_operation_time"] = db.command("hello")["operationTime"]
        db.search_state.update_one({"_id": STATE_ID}, {"$set": {"ready": False, "index_uuid": index_uuid}}, upsert=True)
    with db.messages.watch(**args) as stream:
        if not token:
            reconcile(db, search)
            # Persist the pre-snapshot position; replay closes the snapshot/change-stream race.
            db.search_state.update_one({"_id": STATE_ID}, {"$set": {
                "start_at_operation_time": args["start_at_operation_time"], "ready": False}}, upsert=True)
        last_kibana = 0
        while True:
            ids = []
            # Read a bounded batch, then resolve current state instead of applying stale event bodies.
            for _ in range(50):
                change = stream.try_next()
                if change is None: break
                if "documentKey" not in change: raise RuntimeError("SEARCH_STREAM_INVALIDATED")
                ids.append(change["documentKey"]["_id"])
            apply_ids(db, search, ids)
            values = {"ready": True, "last_seen_at": utcnow(), "index_uuid": index_uuid,
                      "last_error": None, "resume_token": stream.resume_token, "projection_version": PROJECTION_VERSION}
            if ids: values["last_change_at"] = utcnow()
            db.search_state.update_one({"_id": STATE_ID}, {"$set": values}, upsert=True)
            if time.monotonic() - last_kibana > 30:
                last_kibana = time.monotonic()
                try:
                    provision(os.getenv("KIBANA_URL", "http://kibana:5601/kibana"), search.alias)
                    db.search_state.update_one({"_id": "kibana-v1"}, {"$set": {"ready": True, "last_seen_at": utcnow()}}, upsert=True)
                except Exception as exc:
                    log.warning("Kibana provisioning pending (%s)", type(exc).__name__)
            if once: return


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger('httpx').setLevel(logging.WARNING)
    settings = Settings()
    client = MongoClient(settings.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=5000)
    db = client[settings.mongo_db]
    search = Search(settings)
    try:
        while True:
            try: consume(db, search)
            except Exception as exc:
                # Never log exception bodies: bulk requests may contain private conversations.
                log.warning("Search synchronization retry (%s)", type(exc).__name__)
                db.search_state.update_one({"_id": STATE_ID}, {"$set": {
                    "ready": False, "last_error": type(exc).__name__, "last_seen_at": utcnow()}}, upsert=True)
                if isinstance(exc, OperationFailure) and exc.code in (136, 237, 260, 280, 286):
                    db.search_state.update_one({"_id": STATE_ID}, {"$unset": {"resume_token": ""}})
                time.sleep(3)
    finally:
        search.close(); client.close()


if __name__ == "__main__": main()
