import json
from agent.pad import advance,next_script
from shared.models import iso

def result(messages):
    return {"ok":True,"code":"SCAN_OK","group_name":"Nhóm kiểm soát issue PWS (Tạm thời)",
        "group_verified":True,"collected_at":iso(),"messages":messages,
        "diagnostics":{"frame_count":len(messages),"text_count":len(messages),"skipped_non_text":0,"possible_gap":False}}
def msgs(start,count):
    return [{"frame_id":"message-frame_"+str(1795681800000+i),"qid":"SYNTHETIC_"+str(i),"sender_name":None,
        "sender_source":"unknown","timestamp_ms":1795681800000+i,"timestamp_source":"frame_id_candidate",
        "display_time":None,"content_raw":"Tin giả lập "+str(i),"has_quote":False,"has_media":False} for i in range(start,start+count)]
def test_backfill_merges_virtualized_batches_and_limits_50(config):
    state={"run_id":"synthetic-pad","sequence":0,"phase":"HISTORY","mode":"initial_backfill","history":[],
        "scrolls":0,"unchanged":0,"verified":True,"possible_gap":False}
    advance(config,state,result(msgs(40,20)))
    assert state["phase"]=="UP"
    advance(config,state,{"ok":True,"code":"SCROLLED"})
    advance(config,state,result(msgs(20,30)))
    assert state["phase"]=="UP"
    advance(config,state,{"ok":True,"code":"SCROLLED"})
    advance(config,state,result(msgs(0,30)))
    assert state["phase"]=="END"
    output=json.loads(next((config.root/"data/spool").glob("*.json")).read_text(encoding="utf-8"))
    assert len(output["messages"])==50 and output["messages"][0]["qid"]=="SYNTHETIC_10"
    assert state["history"]==[]

def test_unverified_selectors_stop_without_snapshot(config):
    state={"run_id":"synthetic-pad","sequence":0,"phase":"SEARCH","verified":False}
    assert advance(config,state,{"ok":False,"code":"SELECTORS_UNVERIFIED"})=="SELECTORS_UNVERIFIED"
    assert state["stop"] and not list((config.root/"data/spool").glob("*.json"))

def test_switch_group_restarts_search_without_reading(config):
    state={"run_id":"synthetic-pad","sequence":0,"phase":"POLL","verified":True}
    advance(config,state,{"ok":False,"code":"GROUP_UNVERIFIED"})
    assert state["phase"]=="SEARCH" and not state["verified"]

def test_catchup_reports_unreached_checkpoint(config):
    state={"run_id":"synthetic-pad","sequence":0,"phase":"HISTORY","mode":"catchup","history":[],
        "scrolls":config.history_max_scrolls,"unchanged":0,"verified":True,"possible_gap":False,
        "catchup_checkpoint":["qid:NOT_VISIBLE"]}
    advance(config,state,result(msgs(0,3)))
    assert state["possible_gap"]

def test_recovery_search_does_not_reset_consecutive_scan_errors(config):
    state={'run_id':'synthetic-pad','sequence':0,'phase':'POLL','verified':True}
    for attempt in range(3):
        advance(config,state,{'ok':False,'code':'DOM_CHANGED'})
        if attempt<2:
            advance(config,state,{'ok':True,'code':'SEARCH_WAIT'})
            assert not state.get('stop')
    assert state['stop'] and state['errors']==3
