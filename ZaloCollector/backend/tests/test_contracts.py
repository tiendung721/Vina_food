import json
from pathlib import Path
import jsonschema,pytest
from pydantic import ValidationError
from shared.models import Message,Snapshot,payload_from_raw
ROOT=Path(__file__).resolve().parents[2]
def test_examples_validate():
    for path in (ROOT/"contracts/examples").glob("*.json"):
        data=json.loads(path.read_text(encoding="utf-8"))
        schema=json.loads((ROOT/"contracts"/("spool-v1.schema.json" if "run_id" in data else "ingest-v1.schema.json")).read_text(encoding="utf-8"))
        jsonschema.validate(data,schema)
def test_message_rejects_missing_timezone():
    example=json.loads((ROOT/"contracts/examples/ingest.json").read_text(encoding="utf-8"))["messages"][0]
    example["collected_at"]="2026-11-26T08:30:00"
    with pytest.raises(ValidationError):Message.model_validate(example)
