"""Create local secrets/config once, without printing secrets."""
import json,os,secrets,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dotenv import dotenv_values
from shared.models import Snapshot,Batch,Message,Heartbeat

def main():
    env=ROOT/".env"
    if not env.exists():
        pw=secrets.token_urlsafe(32)
        values={"APP_ENV":"development","APP_TIMEZONE":"Asia/Ho_Chi_Minh","APP_BASE_URL":"http://127.0.0.1:8080",
            "MONGO_ROOT_USERNAME":"vinafood_root","MONGO_ROOT_PASSWORD":secrets.token_urlsafe(32),
            "MONGO_APP_USERNAME":"vinafood_app","MONGO_APP_PASSWORD":pw,"MONGO_DB":"vinafood_zalo",
            "MONGO_URI":"mongodb://vinafood_app:"+pw+"@mongo:27017/vinafood_zalo?authSource=vinafood_zalo",
            "ADMIN_USERNAME":"admin","ADMIN_BOOTSTRAP_PASSWORD":secrets.token_urlsafe(24),
            "COLLECTOR_ID":"vinafood-win-01","VINAFOOD_COLLECTOR_TOKEN":secrets.token_urlsafe(48),
            "SESSION_COOKIE_SECURE":"false","SESSION_TTL_HOURS":"8"}
        with env.open("x",encoding="utf-8") as f:f.write("".join(k+"="+v+"\n" for k,v in values.items()))
    from collector_windows.agent.config import Config
    cfg=ROOT/"collector_windows/config/collector.json"
    cfg.parent.mkdir(parents=True,exist_ok=True)
    if not cfg.exists():cfg.write_text(json.dumps(Config().model_dump(),ensure_ascii=False,indent=2),encoding="utf-8")
    example=cfg.with_name("collector.example.json")
    if not example.exists():example.write_text(json.dumps(Config().model_dump(),ensure_ascii=False,indent=2),encoding="utf-8")
    Config().folders()
    print("Local configuration ready. Existing credentials and config were preserved.")
if __name__=="__main__":main()
