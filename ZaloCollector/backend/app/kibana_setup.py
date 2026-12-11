"""Install an editable starter dashboard once, without overwriting user edits."""
import json
import httpx
from .search import DATA_VIEW_ID, DASHBOARD_ID
from .dashboard_design import premium_objects


def saved_objects(alias):
    return premium_objects(alias, DASHBOARD_ID, DATA_VIEW_ID)


def provision(url, alias):
    with httpx.Client(base_url=url, timeout=20, trust_env=False, headers={"kbn-xsrf": "vinafood-setup"}) as client:
        existing = client.get("/api/saved_objects/dashboard/" + DASHBOARD_ID)
        if existing.status_code == 200: return
        existing.raise_for_status() if existing.status_code != 404 else None
        body = "\n".join(json.dumps(item, ensure_ascii=False) for item in saved_objects(alias)) + "\n"
        response = client.post("/api/saved_objects/_import", params={"overwrite": "false"},
                               files={"file": ("vinafood.ndjson", body.encode(), "application/ndjson")})
        response.raise_for_status()
        if not response.json().get("success"): raise RuntimeError("KIBANA_IMPORT_FAILED")
