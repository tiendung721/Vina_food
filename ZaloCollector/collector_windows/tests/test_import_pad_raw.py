import json
import pytest

from scripts.import_pad_raw import import_files
from agent.spool import ingest_once


def source(config, tmp_path, *, group=None, suffix='one'):
    path = tmp_path / f'raw_{suffix}.jsonl'
    body = {'group_name': group or config.group_name, 'collected_at': '2026-12-07T03:39:08Z',
            'messages': [
                {'frame_id': 'message-frame_1795681800000_full_suffix', 'qid': 'SYNTHETIC_IMPORT',
                 'timestamp_ms_candidate': 1795681800000, 'sender': None, 'text': 'Tin giả lập 🌾',
                 'has_quote': False, 'photo_count': 0, 'files': []},
                {'frame_id': 'message-frame_1795681800001', 'text': None, 'photo_count': 1},
            ]}
    path.write_text(json.dumps(body, ensure_ascii=False) + '\n', encoding='utf-8')
    return path


def test_preview_preserves_raw_and_does_not_publish(config, tmp_path):
    path = source(config, tmp_path)
    before = path.read_bytes()
    result = import_files([path], config)
    assert result == {'applied': False, 'source_files': 1, 'snapshots': 1,
                      'text_observations': 1, 'skipped_non_text': 1}
    assert path.read_bytes() == before
    assert not list((config.root / 'data/spool').glob('*.json'))


def test_import_replay_uses_existing_identity_and_preserves_source(config, db, tmp_path):
    path = source(config, tmp_path)
    before = path.read_bytes()
    import_files([path], config, apply=True)
    assert ingest_once(db, config)['accepted'] == 1
    import_files([path], config, apply=True)
    assert ingest_once(db, config)['accepted'] == 0
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0] == 1
    payload = json.loads(db.execute('SELECT payload_json FROM messages').fetchone()[0])
    assert payload['frame_id'] == 'message-frame_1795681800000_full_suffix'
    assert payload['sender_name'] is None
    assert payload['content_raw'] == 'Tin giả lập 🌾'
    assert path.read_bytes() == before


def test_foreign_group_blocks_all_selected_files(config, tmp_path):
    valid = source(config, tmp_path)
    foreign = source(config, tmp_path, group='SYNTHETIC_OTHER_GROUP', suffix='foreign')
    with pytest.raises(ValueError, match='GROUP_UNVERIFIED'):
        import_files([valid, foreign], config, apply=True)
    assert not list((config.root / 'data/spool').glob('*.json'))


def test_partial_jsonl_is_not_published_and_error_has_no_message_content(config, tmp_path):
    path = source(config, tmp_path)
    with path.open('a', encoding='utf-8') as handle:
        handle.write('{"messages": PRIVATE_SENTINEL')
    with pytest.raises(ValueError) as exc:
        import_files([path], config, apply=True)
    assert str(exc.value) == 'INVALID_SOURCE: line 2'
    assert not list((config.root / 'data/spool').glob('*.json'))
