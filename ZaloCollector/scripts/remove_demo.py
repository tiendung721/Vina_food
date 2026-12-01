"""Remove only seed records with SYNTHETIC_ identity hashes, after a concrete reviewed plan."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--confirm-synthetic-only",action="store_true");args=parser.parse_args()
    # Require both the fixture frame namespace and its explicit content marker.
    # Review the preview before applying; this is never a general message deletion tool.
    query={"frame_id":{"$regex":"^message-frame_[0-9]{13}_synthetic-"},
           "content_raw":{"$regex":"^\\[DỮ LIỆU GIẢ LẬP\\]"}}
    action="const r=c.deleteMany(q); print(JSON.stringify({deleted:r.deletedCount}));" if args.confirm_synthetic_only else "print(JSON.stringify({planned:c.countDocuments(q),apply:false}));"
    code="const c=db.getSiblingDB(process.env.MONGO_DB).messages;const q="+json.dumps(query,ensure_ascii=True)+";"+action
    command='mongosh --quiet --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --file /dev/stdin'
    result=subprocess.run(["docker","compose","exec","-T","mongo","sh","-c",command],cwd=ROOT,input=code,
        text=True,capture_output=True,encoding="utf-8")
    if result.returncode:raise RuntimeError("SYNTHETIC_CLEANUP_FAILED")
    print(result.stdout.strip())
if __name__=="__main__":main()
