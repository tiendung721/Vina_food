"""Development-only restart check. Never removes volumes."""
import json,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from dotenv import dotenv_values
from scripts.backup_local import manifest
def main():
    env=dotenv_values(ROOT/".env")
    if env.get("APP_ENV")!="development":raise RuntimeError("Development only")
    before=manifest(env["MONGO_DB"])
    for command in (["docker","compose","down"],["docker","compose","up","-d","--wait","--wait-timeout","90"]):
        result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True)
        if result.returncode:raise RuntimeError("Docker restart failed; inspect Docker status locally")
    after=manifest(env["MONGO_DB"])
    if before!=after:raise RuntimeError("RESTART_MANIFEST_MISMATCH")
    print(json.dumps({"restart_verified":True,"volumes_removed":False,
        "collections":{k:v["count"] for k,v in after.items()}}))
if __name__=="__main__":main()

