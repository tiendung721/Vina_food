"""Backup via the container. Credentials remain environment variables inside Mongo container."""
import argparse,json,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]

def run(args,input=None):
    result=subprocess.run(["docker","compose",*args],cwd=ROOT,input=input,text=True,
                          capture_output=True,encoding="utf-8")
    if result.returncode:
        raise RuntimeError("Docker backup/restore command failed; inspect locally without sharing secrets")
    return result.stdout

def manifest(database):
    # Only stable application collections; sessions/rate windows can expire during verification.
    script="""const crypto=require('crypto');const d=db.getSiblingDB(%s);const result={};
    for (const name of ['messages','groups','collectors','admin_users']) {
      const c=d.getCollection(name);const rows=c.find().sort({_id:1}).toArray();
      result[name]={count:rows.length,hash:crypto.createHash('sha256').update(EJSON.stringify(rows)).digest('hex'),
        indexes:c.getIndexes().map(x=>({name:x.name,key:x.key,unique:x.unique||false,
          partialFilterExpression:x.partialFilterExpression||null,expireAfterSeconds:x.expireAfterSeconds??null})).sort((a,b)=>a.name.localeCompare(b.name))};
    } print(JSON.stringify(result));""" % json.dumps(database)
    command='mongosh --quiet --host localhost --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --file /dev/stdin'
    output=run(["exec","-T","mongo","sh","-c",command],script)
    return json.loads(output.strip().splitlines()[-1])

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--verify-restore",action="store_true");args=parser.parse_args()
    from dotenv import dotenv_values
    env=dotenv_values(ROOT/".env");database=env["MONGO_DB"]
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid4().hex[:8]
    name="vinafood_"+stamp+".archive.gz";inside="/data/backup/"+name
    folder=ROOT/"data/backups";folder.mkdir(parents=True,exist_ok=True)
    before=manifest(database) if args.verify_restore else None
    command='umask 077; mkdir -p /data/backup; mongodump --quiet --host localhost --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --db "$MONGO_DB" --archive="'+inside+'" --gzip'
    run(["exec","-T","mongo","sh","-c",command])
    target=folder/name;run(["cp","mongo:"+inside,str(target)])
    result={"backup":str(target),"bytes":target.stat().st_size}
    if args.verify_restore:
        if env.get("APP_ENV")!="development":raise RuntimeError("Restore verification requires development environment")
        restored=database+"_restore_check_"+uuid4().hex[:8]
        command='mongorestore --quiet --host localhost --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --archive="'+inside+'" --gzip --nsFrom="'+database+'.*" --nsTo="'+restored+'.*"'
        run(["exec","-T","mongo","sh","-c",command])
        after=manifest(restored)
        if before!=after:raise RuntimeError("RESTORE_MANIFEST_MISMATCH")
        result.update(restore_verified=True,restore_database=restored,collections={k:v["count"] for k,v in before.items()})
        (folder/(name+".verification.json")).write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))
if __name__=="__main__":main()
