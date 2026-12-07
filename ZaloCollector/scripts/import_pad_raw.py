"""Import explicitly selected PAD test JSONL files into the text-only spool.

Source files are preserved. No message text or credentials are printed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector_windows.agent.config import load
from collector_windows.agent.pad import atomic
from shared.models import RawMessage, Snapshot, group_name, payload_from_raw


def plan_file(path, config):
    path = Path(path)
    blob = path.read_bytes()
    if len(blob) > 16 * 1024 * 1024:
        raise ValueError('SOURCE_TOO_LARGE')
    run = 'pad-import-' + hashlib.sha256(blob).hexdigest()[:32]
    snapshots = []
    skipped = 0
    for sequence, line in enumerate(blob.decode('utf-8-sig').splitlines(), 1):
        if not line.strip():
            continue
        try:
            source = json.loads(line)
            if group_name(source.get('group_name', '')) != group_name(config.group_name):
                raise ValueError('GROUP_UNVERIFIED')
            records = source['messages']
            if not isinstance(records, list) or len(records) > 500:
                raise ValueError('INVALID_SOURCE')
            messages = []
            media_only = 0
            for record in records:
                text = record.get('text')
                if text is None or (isinstance(text, str) and not text.strip()):
                    media_only += 1
                    continue
                sender = record.get('sender') or None
                stamp = record.get('timestamp_ms_candidate')
                message = RawMessage.model_validate({
                    'frame_id': record.get('frame_id'), 'qid': record.get('qid'),
                    'sender_name': sender, 'sender_source': 'displayed' if sender else 'unknown',
                    'timestamp_ms': stamp, 'timestamp_source': 'frame_id_candidate' if stamp is not None else 'unknown',
                    'display_time': None, 'content_raw': text,
                    'has_quote': record.get('has_quote'),
                    'has_media': bool(record.get('photo_count') or record.get('files')),
                })
                messages.append(message.model_dump(mode='json'))
            snapshot = Snapshot.model_validate({
                'schema_version': 1, 'collector_id': config.collector_id, 'run_id': run,
                'sequence': sequence, 'group_id': config.group_id, 'group_name': config.group_name,
                'group_verified': True, 'scan_mode': 'initial_backfill',
                'collected_at': source['collected_at'], 'messages': messages,
                'diagnostics': {'frame_count': len(records), 'text_count': len(messages),
                                'skipped_non_text': media_only, 'possible_gap': True},
            })
            for message in messages:
                payload_from_raw(snapshot, message)
            snapshots.append(snapshot.model_dump(mode='json'))
            skipped += media_only
        except Exception as exc:
            code = 'GROUP_UNVERIFIED' if str(exc) == 'GROUP_UNVERIFIED' else 'INVALID_SOURCE'
            # Pydantic exceptions may contain conversation text: never expose them.
            raise ValueError(f'{code}: line {sequence}') from None
    return snapshots, skipped


def import_files(paths, config, *, apply=False):
    # Validate every selected file before publishing any snapshot.
    plans = [plan_file(path, config) for path in paths]
    snapshots = [snapshot for plan, _ in plans for snapshot in plan]
    if apply:
        config.folders()
        for snapshot in snapshots:
            name = f"scan_{snapshot['run_id']}_{snapshot['sequence']:06d}.json"
            atomic(config.root / 'data/spool' / name, snapshot)
    return {'applied': apply, 'source_files': len(paths), 'snapshots': len(snapshots),
            'text_observations': sum(len(snapshot['messages']) for snapshot in snapshots),
            'skipped_non_text': sum(skipped for _, skipped in plans)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, nargs='+', required=True)
    parser.add_argument('--config')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        result = import_files(args.source, load(args.config), apply=args.apply)
    except (OSError, UnicodeError, ValueError) as exc:
        code = str(exc) if isinstance(exc, ValueError) and str(exc).startswith(('GROUP_UNVERIFIED', 'INVALID_SOURCE', 'SOURCE_TOO_LARGE')) else 'SOURCE_READ_FAILED'
        print(json.dumps({'error': code}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
