import copy,json
import pytest
from agent.config import Config
from agent.database import connect

@pytest.fixture
def config(tmp_path,monkeypatch):
    c=Config(root_dir=str(tmp_path))
    c.folders();monkeypatch.setenv(c.collector_token_env,"t"*48)
    return c

@pytest.fixture
def db(config):
    conn=connect(config.root);yield conn;conn.close()

def snapshot(messages=None,sequence=1,run="synthetic-test"):
    return {"schema_version":1,"collector_id":"vinafood-win-01","run_id":run,"sequence":sequence,
        "group_id":"pws_demo","group_name":"Nhóm kiểm soát issue PWS (Tạm thời)","group_verified":True,
        "scan_mode":"poll","collected_at":"2026-11-26T08:30:00Z",
        "messages":messages if messages is not None else [raw()],
        "diagnostics":{"frame_count":1,"text_count":1,"skipped_non_text":0,"possible_gap":False}}

def raw(frame="message-frame_1795681800000",qid="SYNTHETIC_QID_1",text="Tin giả lập.\nDòng thứ hai @Thành viên 🌾"):
    return {"frame_id":frame,"qid":qid,"sender_name":None,"sender_source":"unknown",
        "timestamp_ms":1795681800000,"timestamp_source":"frame_id_candidate","display_time":None,
        "content_raw":text,"has_quote":False,"has_media":False}

def write(config,data,name="scan.json",bom=False):
    p=config.root/"data/spool"/name
    p.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8-sig" if bom else "utf-8")
    return p
