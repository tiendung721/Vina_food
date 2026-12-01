"""Explicit synthetic seed: only create spool, no direct database inserts."""
import argparse,json,sys,time
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from collector_windows.agent.config import load
from collector_windows.agent.pad import atomic
from shared.models import iso

def fixture(run=None):
    run=run or "synthetic-"+str(uuid4())
    ms=int(time.time()*1000)
    texts=["[DỮ LIỆU GIẢ LẬP] Kiểm tra kết nối thu tin.\nDòng thứ hai có tiếng Việt và 🌾.",
        "[DỮ LIỆU GIẢ LẬP] @Thành viên A đã nhận được thông báo.",
        "[DỮ LIỆU GIẢ LẬP] <script>window.__unsafe=true</script> chỉ là văn bản."]
    return {"schema_version":1,"collector_id":"vinafood-win-01","run_id":run,"sequence":1,"group_id":"pws_demo",
        "group_name":"Nhóm kiểm soát issue PWS (Tạm thời)","group_verified":True,"scan_mode":"poll",
        "collected_at":iso(),"messages":[{"frame_id":"message-frame_"+str(ms+i)+"_"+run,
        "qid":"SYNTHETIC_"+run+"_"+str(i),"sender_name":"Người dùng giả lập","sender_source":"displayed",
        "timestamp_ms":ms+i,"timestamp_source":"frame_id_candidate","display_time":None,
        "content_raw":text,"has_quote":False,"has_media":False} for i,text in enumerate(texts)],
        "diagnostics":{"frame_count":3,"text_count":3,"skipped_non_text":0,"possible_gap":False}}
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--config");parser.add_argument("--count",type=int,default=1);args=parser.parse_args()
    c=load(args.config);c.folders()
    for _ in range(args.count):
        data=fixture();data["collector_id"]=c.collector_id;data["group_id"]=c.group_id;data["group_name"]=c.group_name
        atomic(c.root/"data/spool"/("scan_"+data["run_id"]+"_1.json"),data)
    print("Created explicitly marked synthetic spool fixtures.")
if __name__=="__main__":main()
