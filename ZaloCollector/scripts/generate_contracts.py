import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from shared.models import Snapshot,Message,Heartbeat,Batch
from shared.runtime import RuntimeConfig,RuntimeReport,PadJob
from shared.deletions import DeletionRule
def main():
    folder=ROOT/"contracts";folder.mkdir(exist_ok=True)
    for filename,model in (("spool-v1.schema.json",Snapshot),("ingest-v1.schema.json",Batch),("heartbeat-v1.schema.json",Heartbeat),
                           ('runtime-config-v1.schema.json',RuntimeConfig),('runtime-report-v1.schema.json',RuntimeReport),('pad-job-v1.schema.json',PadJob),('deletion-rule-v1.schema.json',DeletionRule)):
        schema=model.model_json_schema()
        if model is Batch:
            message=Message.model_json_schema()
            schema.setdefault("$defs",{}).update(message.pop("$defs",{}))
            schema["$defs"]["Message"]=message
            schema["properties"]["messages"]["items"]={"$ref":"#/$defs/Message"}
        if model is Snapshot:
            from shared.models import RawMessage
            schema.setdefault("$defs",{})["RawMessage"]=RawMessage.model_json_schema()
            schema["properties"]["messages"]["items"]={"$ref":"#/$defs/RawMessage"}
        schema["$schema"]="https://json-schema.org/draft/2020-12/schema"
        (folder/filename).write_text(json.dumps(schema,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Contracts generated from shared Pydantic models.")
if __name__=="__main__":main()
