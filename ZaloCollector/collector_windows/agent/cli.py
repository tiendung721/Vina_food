import argparse,json,logging,logging.handlers,os,signal,sys,time
from contextlib import contextmanager,nullcontext
from pathlib import Path
import httpx
from shared.models import iso
from .config import load,ROOT
from .database import connect
from .spool import ingest_once
from .uploader import sync_once
from .heartbeat import send

@contextmanager
def writer_lock(root):
    path=Path(root)/"data/agent.lock"
    path.parent.mkdir(parents=True,exist_ok=True)
    f=path.open("a+b")
    try:
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            if path.stat().st_size==0:f.write(b"0");f.flush();f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        f.close();raise RuntimeError("AGENT_ALREADY_RUNNING")
    try:yield
    finally:
        f.seek(0)
        if os.name=="nt":msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:fcntl.flock(f,fcntl.LOCK_UN)
        f.close()

def status(db):
    return {"outbox":{r["status"]:r["n"] for r in db.execute("SELECT status,count(*) n FROM outbox GROUP BY status")},
        "messages":db.execute("SELECT count(*) FROM messages").fetchone()[0],
        "last_errors":{r['last_error_code']:r['n'] for r in db.execute('SELECT last_error_code,count(*) n FROM outbox WHERE last_error_code IS NOT NULL GROUP BY last_error_code')},
        "diagnostics":db.execute("SELECT count(*) FROM diagnostic_items").fetchone()[0],
        "groups":{r["state"]:r["n"] for r in db.execute("SELECT json_extract(state_json,'$.state') AS state,count(*) n FROM runtime_groups GROUP BY state")}}

def main():
    parser=argparse.ArgumentParser(description="Vinafood text collector Agent")
    parser.add_argument("--config")
    parser.add_argument("--dry-run",action="store_true")
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("init","run","ingest-once","sync-once","status","doctor","prepare-pad"):sub.add_parser(name)
    ex=sub.add_parser("export");ex.add_argument("--format",choices=["jsonl"],default="jsonl");ex.add_argument("--output")
    retry=sub.add_parser("retry-dead-letter");retry.add_argument("--id",required=True)
    cleanup=sub.add_parser('cleanup');cleanup.add_argument('--apply',action='store_true')
    backup=sub.add_parser("backup");backup.add_argument("--output",required=True)
    args=parser.parse_args();config=load(args.config)
    if args.dry_run:
        print(json.dumps({"dry_run":True,"command":args.command,"network":False,"database_write":False}))
        return
    config.folders()
    if args.command=="prepare-pad":
        if config.runtime_mode=='managed':
            from scripts.build_pad_managed import build
            print(json.dumps({'flow':str(build(config))},ensure_ascii=False));return
        from .pad import prepare
        print(json.dumps(prepare(config),ensure_ascii=False));return
    if args.command=="doctor":
        checks={"python":sys.version.split()[0],"root":str(config.root),"token_configured":len(config.token)>=32}
        try:
            with httpx.Client(timeout=5) as c:checks["backend_ready"]=c.get(config.api_base_url+"/health/ready").status_code==200
        except httpx.HTTPError:checks["backend_ready"]=False
        checks["pad_health_exists"]=(config.root/"data/collector_health.json").exists()
        db=connect(config.root);checks["sqlite_integrity"]=db.execute("PRAGMA integrity_check").fetchone()[0]
        checks['runtime_mode']=config.runtime_mode
        if config.runtime_mode=='managed':
            checks.pop('pad_health_exists',None)
            checks['schedule_seconds']=config.schedule_seconds
            checks['pad_auto_launch']=config.pad_auto_launch
            checks['pad_flow']=config.pad_flow_id or config.pad_flow_name
            row=db.execute("SELECT value FROM runtime_meta WHERE key='last_pad_at'").fetchone()
            checks['last_pad_at']=json.loads(row[0]) if row else None
            checks['pad_command_exists']=(config.root/'data/pad_runtime/current.js').exists()
            checks['configured_groups']=db.execute('SELECT count(*) FROM runtime_groups').fetchone()[0]
        db.close()
        print(json.dumps(checks,ensure_ascii=False));return
    with (nullcontext() if args.command in ('status','export') else writer_lock(config.root)):
        db=connect(config.root)
        try:
            if args.command in ("init","status"):result=status(db)
            elif args.command=="ingest-once":result=ingest_once(db,config)
            elif args.command=="sync-once":result=sync_once(db,config)
            elif args.command=='cleanup':
                from .retention import cleanup
                result=cleanup(db,config,apply=args.apply)
            elif args.command=="retry-dead-letter":
                change=db.execute("UPDATE outbox SET status='RETRY',next_retry_at=0,last_error_code=NULL WHERE event_id=? AND status IN ('DEAD_LETTER','RETRY')",(args.id,))
                result={"updated":change.rowcount}
            elif args.command=="export":
                target=Path(args.output).resolve() if args.output else config.root/"data/exports"/("export_"+str(int(time.time()))+".jsonl")
                with target.open("x",encoding="utf-8") as f:
                    for row in db.execute("SELECT payload_json FROM messages WHERE purged_at IS NULL ORDER BY created_at"):f.write(row[0]+"\n")
                result={"output":str(target)}
            elif args.command=="backup":
                import sqlite3
                target=Path(args.output).resolve()
                if target.exists():raise RuntimeError("BACKUP_TARGET_EXISTS")
                dest=sqlite3.connect(target);db.backup(dest);dest.close();result={"output":str(target)}
            else:
                handler=logging.handlers.RotatingFileHandler(config.root/"data/logs/agent.log",maxBytes=2_000_000,backupCount=5,encoding="utf-8")
                logging.basicConfig(level=logging.INFO,handlers=[handler],format="%(asctime)s %(levelname)s %(message)s")
                if config.runtime_mode=='managed':
                    from .managed import run
                    run(db,config)
                    return
                stop=config.root/"data/agent.stop";stop.unlink(missing_ok=True)
                running=True
                def halt(*unused):
                    nonlocal running
                    running=False
                signal.signal(signal.SIGINT,halt);signal.signal(signal.SIGTERM,halt)
                last_heartbeat=0;last_error=None
                print("Agent running. Stop with stop_agent.bat or Ctrl+C. No message text is logged.")
                while running and not stop.exists():
                    try:
                        counts=ingest_once(db,config)
                        result=sync_once(db,config)
                        if result.get('error') and result.get('error')!=last_error:logging.warning('UPLOAD_ERROR code=%s',result['error'])
                        last_error=result.get("error")
                        if counts["files"]:logging.info("spool_files=%s accepted=%s diagnostics=%s",counts["files"],counts["accepted"],counts["diagnostics"])
                        if time.monotonic()-last_heartbeat>=config.heartbeat_seconds:
                            send(db,config,last_error);last_heartbeat=time.monotonic()
                    except OSError:
                        last_error="DISK_FULL";logging.error("LOCAL_IO_ERROR")
                    except Exception:
                        last_error="AGENT_ERROR";logging.error("AGENT_CYCLE_ERROR")
                    for _ in range(10):
                        if not running or stop.exists():break
                        time.sleep(.1)
                result=status(db);logging.info("Agent stopped")
            print(json.dumps(result,ensure_ascii=False))
        finally:db.close()

if __name__=="__main__":main()
