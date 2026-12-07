import copy
import json
from datetime import timedelta

import httpx
from agent.spool import process_file
from agent.uploader import sync_once
from agent.retention import cleanup
from shared.models import iso, utcnow, Message
from scripts.backfill_collection_times import backfill
from .conftest import raw, snapshot, write


def ack(request):
    body = json.loads(request.content)
    return httpx.Response(200, json={'schema_version': 1, 'batch_id': body['batch_id'], 'results': [
        {'item_index': i, 'event_id': item['event_id'], 'status': 'duplicate', 'server_message_id': 'server-' + str(i)}
        for i, item in enumerate(body['messages'])]})


def later(data, sequence=2):
    result = copy.deepcopy(data)
    result['sequence'] = sequence
    result['collected_at'] = '2026-11-26T09:45:00Z'
    return result


def test_rescan_refreshes_only_seen_rows_and_preserves_first_metadata(db, config):
    data = snapshot([raw(), raw('message-frame_1795681800001', 'SYNTHETIC_OTHER')])
    process_file(db, config, write(config, data))
    with httpx.Client(transport=httpx.MockTransport(ack)) as client:
        assert sync_once(db, config, client)['sent'] == 2
        original = [json.loads(row[0]) for row in db.execute('SELECT payload_json FROM messages ORDER BY frame_id')]
        update = later(data); update['messages'] = update['messages'][:1]
        assert process_file(db, config, write(config, update, 'later.json'))['duplicate'] == 1
        assert dict(db.execute('SELECT status,count(*) FROM outbox GROUP BY status').fetchall()) == {'ACKED': 1, 'PENDING': 1}
        assert sync_once(db, config, client)['sent'] == 1
    rows = [json.loads(row[0]) for row in db.execute('SELECT payload_json FROM messages ORDER BY frame_id')]
    assert len(rows) == 2
    assert rows[0]['event_id'] == original[0]['event_id']
    assert rows[0]['collected_at'] == original[0]['collected_at']
    assert rows[0]['content_raw'] == original[0]['content_raw']
    assert rows[0]['last_collected_at'] == update['collected_at']
    assert rows[1]['last_collected_at'] == original[1]['last_collected_at']


def test_older_replay_does_not_move_time_backward_or_resend(db, config):
    data = snapshot(); process_file(db, config, write(config, data))
    process_file(db, config, write(config, later(data), 'new.json'))
    with httpx.Client(transport=httpx.MockTransport(ack)) as client:
        sync_once(db, config, client)
    old = copy.deepcopy(data); old['sequence'] = 3
    process_file(db, config, write(config, old, 'old.json'))
    assert db.execute('SELECT status FROM outbox').fetchone()[0] == 'ACKED'
    payload = json.loads(db.execute('SELECT payload_json FROM messages').fetchone()[0])
    assert payload['last_collected_at'] == later(data)['collected_at']


def test_new_observation_during_an_ack_remains_pending(db, config):
    data = snapshot(); process_file(db, config, write(config, data))
    captured = []
    def handler(request):
        body = json.loads(request.content); captured.append(body['messages'][0])
        if len(captured) == 1:
            process_file(db, config, write(config, later(data), 'new.json'))
        return ack(request)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        sync_once(db, config, client)
        assert db.execute('SELECT status FROM outbox').fetchone()[0] == 'PENDING'
        sync_once(db, config, client)
    assert captured[0]['event_id'] == captured[1]['event_id']
    assert captured[0]['last_collected_at'] < captured[1]['last_collected_at']
    assert db.execute('SELECT status FROM outbox').fetchone()[0] == 'ACKED'


def test_changed_content_cannot_refresh_time(db, config):
    data = snapshot(); process_file(db, config, write(config, data))
    changed = later(data); changed['messages'][0]['content_raw'] = 'Nội dung giả lập đã thay đổi'
    counts = process_file(db, config, write(config, changed, 'changed.json'))
    assert counts['diagnostics'] == 1
    stored = json.loads(db.execute('SELECT payload_json FROM messages').fetchone()[0])
    assert stored['last_collected_at'] == data['collected_at']


def test_rescan_of_retained_receipt_can_sync_with_the_same_identity(db, config):
    data = snapshot(); process_file(db, config, write(config, data))
    old = iso(utcnow() - timedelta(days=40))
    db.execute('UPDATE spool_files SET processed_at=?', (old,))
    db.execute("UPDATE outbox SET status='ACKED',acked_at=?,server_message_id='server-old'", (old,))
    original_id = db.execute('SELECT event_id FROM messages').fetchone()[0]
    cleanup(db, config, True)
    process_file(db, config, write(config, later(data), 'new.json'))
    row = db.execute('SELECT * FROM messages').fetchone()
    stored = Message.model_validate_json(row['payload_json'])
    assert str(stored.event_id) == original_id
    assert row['purged_at'] is None
    assert stored.collected_at.isoformat().startswith('2026-11-26T08:30:00')
    assert db.execute('SELECT status FROM outbox').fetchone()[0] == 'PENDING'


def test_backfill_recovers_recorded_time_and_is_idempotent(db, config):
    data = snapshot(); process_file(db, config, write(config, data))
    process_file(db, config, write(config, later(data), 'new.json'))
    payload = json.loads(db.execute('SELECT payload_json FROM messages').fetchone()[0])
    payload.pop('last_collected_at')
    db.execute('UPDATE messages SET payload_json=?', (json.dumps(payload),))
    db.execute("UPDATE outbox SET status='ACKED'")
    assert backfill(db, config)['messages_refreshed'] == 1
    assert db.execute('SELECT status FROM outbox').fetchone()[0] == 'ACKED'
    assert backfill(db, config, apply=True)['messages_refreshed'] == 1
    assert backfill(db, config, apply=True)['messages_refreshed'] == 0
    stored = json.loads(db.execute('SELECT payload_json FROM messages').fetchone()[0])
    assert stored['last_collected_at'] == later(data)['collected_at']
    assert stored['collected_at'] == data['collected_at']
