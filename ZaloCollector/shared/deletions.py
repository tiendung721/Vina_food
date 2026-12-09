"""Content-free deletion receipts shared by the API and Windows collector."""
from typing import Literal
from pydantic import Field
from .models import StrictModel, digest


def group_source(group):
    return 'zalo:'+digest(group['expected_row_id']) if group.get('expected_row_id') else 'group:'+group['group_id']


class DeletionRule(StrictModel):
    message_id: str = Field(pattern=r'^[0-9a-f]{24}$')
    group_id: str = Field(min_length=1,max_length=100)
    group_name: str = Field(default='',max_length=300)
    source_key: str = Field(min_length=1,max_length=200)
    event_id: str = Field(max_length=100)
    qid_hash: str | None = Field(default=None,pattern=r'^[0-9a-f]{64}$')
    frame_id: str | None = Field(default=None,max_length=512)
    state: Literal['trashed','restored','purged']
    change_id: str = Field(max_length=100)
    recovery_request_id: str | None = Field(default=None, max_length=100)


class BlockedIdentity(StrictModel):
    qid_hash: str | None = None
    frame_id: str | None = None


def matches(rule, group_id, source_key, item, raw=False):
    if group_id!=rule['group_id'] and (not source_key or source_key!=rule['source_key']):
        return False
    qid=digest(item['qid']) if raw and item.get('qid') else item.get('qid_hash')
    return bool((rule.get('qid_hash') and qid==rule['qid_hash']) or
                (rule.get('frame_id') and item.get('frame_id')==rule['frame_id']) or
                (item.get('event_id') and str(item['event_id'])==rule['event_id']))
