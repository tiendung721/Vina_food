"""Update local dashboard saved objects, exporting the existing design for rollback."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.dashboard_design import premium_objects
from backend.app.search import DASHBOARD_ID, DATA_VIEW_ID, LEGACY_DASHBOARD_ID


# Use the existing internal Docker connection; no new ports, user credentials,
# authentication settings, or API routes are needed to install visualizations.
REMOTE = """
import json, sys, httpx
payload = json.load(sys.stdin)
with httpx.Client(base_url='http://kibana:5601/kibana', timeout=90, trust_env=False,
                  headers={'kbn-xsrf': 'vinafood-dashboard-design'}) as client:
    if payload['operation'] == 'export':
        existing = client.get('/api/saved_objects/dashboard/' + payload['id'])
        dashboard_id = payload['id']
        if existing.status_code == 404 and payload.get('legacy_id'):
            dashboard_id = payload['legacy_id']
        else:
            existing.raise_for_status()
        response = client.post('/api/saved_objects/_export', json={
            'objects': [{'type': 'dashboard', 'id': dashboard_id}],
            'includeReferencesDeep': True, 'excludeExportDetails': True})
    else:
        existing = client.get('/api/saved_objects/index-pattern/' + payload['view_id'])
        if existing.status_code not in (200, 404):
            existing.raise_for_status()
        objects = payload['objects']
        if existing.status_code == 200:
            objects = [obj for obj in objects if obj['type'] != 'index-pattern']
        body = '\\n'.join(json.dumps(obj, ensure_ascii=False) for obj in objects) + '\\n'
        response = client.post('/api/saved_objects/_import', params={'overwrite': 'true'},
            files={'file': ('vinafood-dashboard.ndjson', body.encode('utf-8'), 'application/ndjson')})
    response.raise_for_status()
    sys.stdout.buffer.write(response.content)
"""


def request(payload):
    result = subprocess.run(['docker', 'compose', 'exec', '-T', 'api', 'python', '-c', REMOTE],
                            input=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                            capture_output=True, cwd=ROOT)
    if result.returncode:
        raise RuntimeError('Kibana saved-object operation failed: ' + result.stderr.decode('utf-8', errors='replace'))
    return result.stdout


def main():
    values = dotenv_values(ROOT / ".env")
    if values.get("APP_ENV") != "development":
        raise RuntimeError("This helper only applies to the local development dashboard.")
    backup = request({'operation': 'export', 'id': DASHBOARD_ID, 'legacy_id': LEGACY_DASHBOARD_ID})
    folder = ROOT / "data" / "backups" / "kibana"
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / ("before-redesign-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".ndjson")
    destination.write_bytes(backup)
    objects = premium_objects(values.get("ELASTICSEARCH_ALIAS", "vinafood-messages"), DASHBOARD_ID, DATA_VIEW_ID)
    result = json.loads(request({'operation': 'import', 'objects': objects, 'view_id': DATA_VIEW_ID}))
    if not result.get("success"):
        raise RuntimeError("Dashboard import failed: " + json.dumps(result.get("errors", [])))
    print("Dashboard updated: " + str(result.get("successCount", 0)) + " saved objects.")
    print("Rollback export: " + str(destination))


if __name__ == "__main__":
    main()
