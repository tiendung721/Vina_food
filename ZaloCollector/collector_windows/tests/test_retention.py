from datetime import timedelta
from shared.models import utcnow,iso
from agent.retention import cleanup
from agent.spool import process_file
from .conftest import snapshot,write

def test_cleanup_preserves_pending_then_deduplicates_tombstone(db,config):
    data=snapshot();process_file(db,config,write(config,data))
    old=iso(utcnow()-timedelta(days=40))
    db.execute("UPDATE spool_files SET processed_at=?",(old,))
    assert cleanup(db,config)["eligible_raw_messages"]==0
    assert cleanup(db,config,True)["eligible_files"]==0
    db.execute("UPDATE outbox SET status='ACKED',acked_at=?,server_message_id='server-id'",(old,))
    plan=cleanup(db,config)
    assert plan["eligible_files"]==1 and plan["eligible_raw_messages"]==1
    assert list((config.root/"data/archive").glob("*.json"))
    cleanup(db,config,True)
    assert not list((config.root/"data/archive").glob("*.json"))
    assert db.execute("SELECT purged_at FROM messages").fetchone()[0]
    # A new scan of the same Zalo identity must not re-create an outbox item.
    data["sequence"]=2;process_file(db,config,write(config,data,"replay.json"))
    assert db.execute("SELECT count(*) FROM outbox").fetchone()[0]==1
    assert db.execute("SELECT status FROM outbox").fetchone()[0]=="ACKED"
