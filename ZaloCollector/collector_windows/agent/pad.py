"""PAD bridge: prepares browser JS and commits snapshots atomically. No browser/session API."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import argparse,json,os,time
from uuid import uuid4
from shared.models import iso,Snapshot
from .config import load
from .cli import writer_lock

def atomic(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+".tmp")
    with temporary.open("w",encoding="utf-8",newline="\n") as f:
        f.write(json.dumps(data,ensure_ascii=False));f.flush();os.fsync(f.fileno())
    os.replace(temporary,path)

def script(config,operation,direction="up"):
    folder=Path(__file__).resolve().parents[1]/"javascript"
    selectors=json.loads((folder/"selectors.json").read_text(encoding="utf-8-sig"))
    context={"group_name":config.group_name,"selectors":selectors,"direction":direction}
    core=(folder/"core.js").read_text(encoding="utf-8")
    return "function ExecuteScript() {\ntry {\n"+core+"\nconst api=createCollector(document,window,"+json.dumps(context,ensure_ascii=True)+");\nreturn JSON.stringify(api."+operation+"());\n} catch (_) { return JSON.stringify({ok:false,code:'DOM_CHANGED'}); }\n}\n"

def prepare(config):
    folder=config.root/"data/pad";folder.mkdir(parents=True,exist_ok=True)
    for name in ("probe","group_search","group_validate","scan_messages","history_scroll"):
        (folder/(name+".js")).write_text(script(config,name),encoding="utf-8")
    return {"folder":str(folder),"selectors_verified":json.loads((Path(__file__).resolve().parents[1]/"javascript/selectors.json").read_text(encoding="utf-8-sig"))["verified"]}

def key(m):
    return ("qid:"+m["qid"]) if m.get("qid") else ("frame:"+m["frame_id"]) if m.get("frame_id") else None

def write_health(config,state,code=None,scan=None):
    state["updated_at"]=time.time()
    if code:state["last_error_code"]=code
    code=state.get("last_error_code")
    atomic(config.root/"data/collector_health.json",{"last_scan_at":scan or state.get("last_scan_at"),
        "state":"ERROR" if code else "STOPPED" if state.get("stop") else "RUNNING",
        "error_code":code,"run_id":state["run_id"],"group_verified":bool(state.get("verified")),
        "last_scan_count":state.get("last_scan_count",0),"possible_gap":state.get("possible_gap",False)})

def commit(config,state,result,mode,messages=None):
    state["sequence"]+=1
    data={"schema_version":1,"collector_id":config.collector_id,"run_id":state["run_id"],
        "sequence":state["sequence"],"group_id":config.group_id,"group_name":result["group_name"],
        "group_verified":True,"scan_mode":mode,"collected_at":result["collected_at"],
        "messages":result["messages"] if messages is None else messages,
        "diagnostics":{**result["diagnostics"],"possible_gap":state.get("possible_gap",False)}}
    data["diagnostics"]["text_count"]=len(data["messages"])
    Snapshot.model_validate(data)
    atomic(config.root/"data/spool"/f"scan_{state['run_id']}_{state['sequence']:06d}.json",data)
    state["last_scan_at"]=result["collected_at"];state["last_scan_count"]=len(data["messages"])

def advance(config,state,result):
    if not result.get("ok"):
        state["errors"]=state.get("errors",0)+1
        if state.get("phase")=="SEARCH":
            state["last_search_reason"]=result.get("reason")
            state["search_candidates"]=result.get("candidate_count")
            state["search_exact_matches"]=result.get("exact_count")
        code=result.get("code","DOM_CHANGED")
        if code in {"GROUP_UNVERIFIED","DOM_CHANGED"} and state["errors"]<3:
            state["phase"]="SEARCH";state["verified"]=False;return code
        state["stop"]=True;return code
    if result.get('code') in {'SCAN_OK','EMPTY_OK'}:state['errors']=0
    state["last_error_code"]=None;phase=state["phase"]
    if phase=="SEARCH":
        if result["code"]=="GROUP_CLICKED":state["phase"]="VALIDATE"
        else:
            state["last_search_reason"]=result.get("reason")
            state["search_candidates"]=result.get("candidate_count")
            state["search_tries"]=state.get("search_tries",0)+1
            if state["search_tries"]>=15:state["stop"]=True;return "GROUP_NOT_FOUND"
    elif phase=="VALIDATE":
        state["verified"]=True;state["phase"]="BEGIN";state["mode"]="initial_backfill"
    elif phase=="BEGIN":
        state["phase"]="HISTORY";state["history"]=[];state["scrolls"]=0;state["unchanged"]=0
    elif phase=="HISTORY":
        previous=len(state["history"])
        known={key(m) for m in state["history"] if key(m)}
        for m in result["messages"]:
            k=key(m)
            if not k or k not in known:
                state["history"].append(m)
                if k:known.add(k)
        state["unchanged"]=state["unchanged"]+1 if len(state["history"])==previous else 0
        hit=bool(set(state.get("catchup_checkpoint",[])) & {key(m) for m in result["messages"]})
        done=(len(state["history"])>=config.history_target if state["mode"]=="initial_backfill" else hit)
        if done or state["scrolls"]>=config.history_max_scrolls or state["unchanged"]>=2:
            history=state["history"]
            if history and all(m.get("timestamp_ms") is not None for m in history):
                history=sorted(history,key=lambda m:m["timestamp_ms"])[-config.history_target:]
            else:
                history=history[:config.history_target]
                if history:state["possible_gap"]=True
            if state["mode"]=="catchup" and not hit:state["possible_gap"]=True
            commit(config,state,result,state["mode"],history)
            state['history']=[]
            atomic(config.root/"data/pad/backfill_report.json",{"mode":state["mode"],"count":len(history),
                "target":config.history_target,"scrolls":state["scrolls"],"checkpoint_reached":hit,
                "reason":"TARGET_REACHED" if done else "SCROLL_LIMIT" if state["scrolls"]>=config.history_max_scrolls else "NO_NEW_VISIBLE_TEXT"})
            state["phase"]="END"
        else:state["phase"]="UP"
    elif phase=="UP":
        state["scrolls"]+=1;state["phase"]="HISTORY"
    elif phase=="END":state["phase"]="POLL"
    elif phase=="POLL":
        current={key(m) for m in result["messages"] if key(m)}
        checkpoint=set(state.get("checkpoint",[]))
        gap=bool(current and checkpoint and not current.intersection(checkpoint))
        commit(config,state,result,"poll")
        if gap:
            state["catchup_checkpoint"]=list(checkpoint);state["mode"]="catchup"
            state["history"]=[];state["scrolls"]=0;state["unchanged"]=0;state["phase"]="HISTORY"
        if current:state["checkpoint"]=list(current)
    return None

def next_script(config,state):
    phase=state["phase"]
    op={"SEARCH":"group_search","VALIDATE":"group_validate","BEGIN":"history_scroll","END":"history_scroll",
        "UP":"history_scroll","HISTORY":"scan_messages","POLL":"scan_messages"}[phase]
    folder=config.root/"data/pad"
    (folder/"current.js").write_text(script(config,op,"bottom" if phase in ("BEGIN","END") else "up"),encoding="utf-8")
    delay=config.poll_seconds if phase=="POLL" else 3.5 if phase=="VALIDATE" else 1.5
    return {"continue":not state.get("stop",False),"delay_seconds":delay,"phase":phase}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=["init","consume","stop"]);parser.add_argument("--config")
    args=parser.parse_args();config=load(args.config);config.folders()
    folder=config.root/"data/pad";folder.mkdir(parents=True,exist_ok=True)
    statepath=folder/"state.json"
    # Atomic short lock protects helper calls; a heartbeat lease protects the whole PAD run.
    with writer_lock(folder):
        if args.command=="init":
            if statepath.exists():
                old=json.loads(statepath.read_text(encoding="utf-8"))
                if not old.get("stop") and time.time()-old.get("updated_at",0)<120:
                    raise RuntimeError("PAD_ALREADY_RUNNING_OR_WAIT_FOR_120_SECOND_LEASE")
            state={"run_id":str(uuid4()),"sequence":0,"phase":"SEARCH","verified":False,
                   "stop":False,"updated_at":time.time(),"possible_gap":False}
            prepare(config)
        else:
            state=json.loads(statepath.read_text(encoding="utf-8"))
            if args.command=="stop":state["stop"]=True
            elif not state.get("stop"):
                if (config.root/"data/stop.flag").exists():state["stop"]=True
                else:
                    try:
                        result=json.loads((folder/"result.json").read_text(encoding="utf-8-sig"))
                        code=advance(config,state,result)
                        (folder/'result.json').unlink(missing_ok=True)
                    except (ValueError,KeyError):code="INVALID_JS_RESULT";state["stop"]=True
                    write_health(config,state,code)
        if state.get("stop"):write_health(config,state)
        else:write_health(config,state)
        atomic(statepath,state)
        output=next_script(config,state) if not state.get("stop") else {"continue":False,"delay_seconds":0,"phase":"STOP"}
        print(json.dumps(output))
if __name__=="__main__":main()
