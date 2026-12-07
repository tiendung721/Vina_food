"""Recover last-observed times from validated spool membership and preserved archives."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from collector_windows.agent.cli import writer_lock
from collector_windows.agent.config import load
from collector_windows.agent.database import connect
from shared.models import Snapshot, group_name, iso, observation_time


def backfill(db, config, *, apply=False):
    payloads = {row['event_id']: json.loads(row['payload_json']) for row in db.execute(
        'SELECT event_id,payload_json FROM messages WHERE group_id=? AND purged_at IS NULL', (config.group_id,))}
    latest = {eid: observation_time(data) for eid, data in payloads.items()}
    archived = {}
    skipped = 0
    for row in db.execute('''SELECT sm.event_id,s.file_id,s.raw_path FROM spool_members sm
            JOIN spool_files s USING(file_id) WHERE s.status IN ('DONE','PARTIAL')'''):
        eid = row['event_id']
        if eid not in payloads:
            continue
        fid = row['file_id']
        if fid not in archived:
            observed = None
            try:
                path = Path(row['raw_path']).resolve()
                allowed = [config.root / 'data/archive', config.root / 'data/quarantine']
                if not any(path.is_relative_to(parent.resolve()) for parent in allowed):
                    raise ValueError('ARCHIVE_OUTSIDE_SCOPE')
                snap = Snapshot.model_validate_json(path.read_text(encoding='utf-8-sig'))
                if (snap.collector_id != config.collector_id or snap.group_id != config.group_id or
                    group_name(snap.group_name) != group_name(config.group_name) or not snap.group_verified or
                    fid != f'{snap.collector_id}:{snap.run_id}:{snap.sequence}'):
                    raise ValueError('ARCHIVE_OUTSIDE_SCOPE')
                observed = snap.collected_at
            except (OSError, ValueError, TypeError):
                skipped += 1
            archived[fid] = observed
        observed = archived[fid]
        if observed is not None and (latest[eid] is None or observed > latest[eid]):
            latest[eid] = observed
    updates = {eid: observed for eid, observed in latest.items()
               if observed is not None and (observation_time(payloads[eid]) is None or observed > observation_time(payloads[eid]))}
    if apply:
        db.execute('BEGIN IMMEDIATE')
        try:
            for eid, observed in updates.items():
                payload = payloads[eid]
                payload['last_collected_at'] = iso(observed)
                db.execute('UPDATE messages SET payload_json=? WHERE event_id=?',
                           (json.dumps(payload, ensure_ascii=False), eid))
                db.execute("""UPDATE outbox SET status='PENDING',attempts=0,next_retry_at=0,
                    lease_until=NULL,last_error_code=NULL WHERE event_id=? AND status='ACKED'""", (eid,))
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return {'applied': apply, 'messages_refreshed': len(updates),
            'archives_checked': len(archived), 'archives_unavailable': skipped}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    config = load(args.config)
    with writer_lock(config.root):
        db = connect(config.root)
        try:
            print(json.dumps(backfill(db, config, apply=args.apply)))
        finally:
            db.close()


if __name__ == '__main__':
    main()
