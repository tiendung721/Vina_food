from datetime import timedelta
from fastapi import Depends, HTTPException
from shared.models import utcnow, iso
from .search import DASHBOARD_ID


def require_search_ready(repo):
    state = repo.db.search_state.find_one({"_id": "messages-v1"}) or {}
    if not state.get("ready") or not state.get("last_seen_at") or utcnow() - state["last_seen_at"] > timedelta(seconds=30):
        raise HTTPException(503, detail="SEARCH_SYNC_PENDING")
    return state


def register_search_routes(app, admin, repo, settings):
    @app.get("/api/v1/analytics/authorize", include_in_schema=False)
    def authorize(s=Depends(admin)):
        return {"authorized": True}

    @app.get("/api/v1/analytics/status")
    def status(s=Depends(admin), r=Depends(repo)):
        state = r.db.search_state.find_one({"_id": "messages-v1"}) or {}
        kibana = r.db.search_state.find_one({"_id": "kibana-v1"}) or {}
        fresh = bool(state.get("last_seen_at") and utcnow() - state["last_seen_at"] < timedelta(seconds=30))
        # The trailing slash changes the iframe's document path for clients
        # already running the previous bundle, which only changed the URL hash.
        dashboard_url = "/kibana/app/dashboards/#/view/" + DASHBOARD_ID
        return {"enabled": settings.search_enabled, "ready": bool(state.get("ready") and fresh),
                "kibana_ready": bool(kibana.get("ready")), "last_seen_at": state.get("last_seen_at"),
                "last_change_at": state.get("last_change_at"), "time_field": "collected_at",
                "dashboard_url": dashboard_url,
                "embed_url": dashboard_url +
                             "?embed=true&show-query-input=true&show-time-filter=true&show-filter-bar=true",
                "updated_at": iso()}
