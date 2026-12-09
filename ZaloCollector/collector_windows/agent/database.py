import sqlite3
from pathlib import Path
from shared.models import iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(event_id TEXT PRIMARY KEY,group_id TEXT NOT NULL,frame_id TEXT,qid_hash TEXT,
 payload_json TEXT NOT NULL,created_at TEXT NOT NULL,content_hash TEXT,purged_at TEXT);
CREATE TABLE IF NOT EXISTS message_aliases(group_id TEXT,identity_kind TEXT,identity_value TEXT,event_id TEXT NOT NULL REFERENCES messages(event_id),
 PRIMARY KEY(group_id,identity_kind,identity_value));
CREATE TABLE IF NOT EXISTS outbox(event_id TEXT PRIMARY KEY REFERENCES messages(event_id),status TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0,next_retry_at REAL NOT NULL DEFAULT 0,lease_until REAL,last_error_code TEXT,
 server_message_id TEXT,acked_at TEXT);
CREATE TABLE IF NOT EXISTS spool_files(file_id TEXT PRIMARY KEY,file_hash TEXT NOT NULL,status TEXT NOT NULL,
 processed_at TEXT NOT NULL,raw_path TEXT,counts TEXT);
CREATE TABLE IF NOT EXISTS spool_members(file_id TEXT REFERENCES spool_files(file_id),event_id TEXT REFERENCES messages(event_id),
 PRIMARY KEY(file_id,event_id));
CREATE TABLE IF NOT EXISTS diagnostic_items(id INTEGER PRIMARY KEY AUTOINCREMENT,event_id TEXT,reason TEXT NOT NULL,raw_ref TEXT,
 created_at TEXT NOT NULL,reported INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS collector_state(group_id TEXT PRIMARY KEY,last_successful_scan_at TEXT,last_candidate_identity TEXT,
 last_seq INTEGER,possible_gap INTEGER,updated_at TEXT);
CREATE TABLE IF NOT EXISTS runtime_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runtime_groups(group_id TEXT PRIMARY KEY,spec_json TEXT NOT NULL,state_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runtime_sessions(session_id TEXT PRIMARY KEY,group_id TEXT NOT NULL,group_name TEXT NOT NULL,started_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runtime_buffer(group_id TEXT,session_id TEXT,identity TEXT,observed_at TEXT NOT NULL,raw_json TEXT NOT NULL,
 PRIMARY KEY(group_id,session_id,identity));
CREATE TABLE IF NOT EXISTS runtime_exports(file_id TEXT PRIMARY KEY,snapshot_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runtime_recoveries(request_id TEXT PRIMARY KEY,spec_json TEXT NOT NULL,state_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS local_deletions(message_id TEXT PRIMARY KEY,rule_json TEXT NOT NULL,cleanup_state TEXT NOT NULL DEFAULT 'PENDING',reported INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS redacted_files(path TEXT,old_hash TEXT,new_hash TEXT NOT NULL,PRIMARY KEY(path,old_hash));
"""
def connect(root):
    path=Path(root)/"data/collector.db";path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=10,isolation_level=None)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON");db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL");db.execute("PRAGMA busy_timeout=10000")
    db.executescript(SCHEMA)
    session_columns={row[1] for row in db.execute('PRAGMA table_info(runtime_sessions)')}
    if 'source_key' not in session_columns:db.execute('ALTER TABLE runtime_sessions ADD COLUMN source_key TEXT')
    columns={row[1] for row in db.execute('PRAGMA table_info(messages)')}
    for name in ('content_hash','purged_at'):
        if name not in columns:db.execute('ALTER TABLE messages ADD COLUMN '+name+' TEXT')
    import json
    from shared.models import digest
    for row in db.execute('SELECT event_id,payload_json FROM messages WHERE content_hash IS NULL').fetchall():
        db.execute('UPDATE messages SET content_hash=? WHERE event_id=?',
                   (digest(json.loads(row['payload_json'])['content_raw']),row['event_id']))
    db.execute("INSERT OR IGNORE INTO schema_migrations VALUES(1,?)",(iso(),))
    db.execute("INSERT OR IGNORE INTO schema_migrations VALUES(2,?)",(iso(),))
    return db
