"""Versioned configuration and reports for the shared, multi-group PAD runner."""
from typing import Literal
from datetime import datetime
from pydantic import Field, field_validator, model_validator
from .models import StrictModel, group_name, Heartbeat
from .deletions import BlockedIdentity, DeletionRule


class GroupSpec(StrictModel):
    group_id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    display_name: str = Field(min_length=1, max_length=300)
    zalo_group_name: str = Field(min_length=1, max_length=300)
    revision: int = Field(ge=1)
    tracking_enabled: bool = False
    tracking_session_id: str | None = Field(default=None, max_length=100)
    verification_request_id: str | None = Field(default=None, max_length=100)
    expected_row_id: str | None = Field(default=None, max_length=512)
    has_messages: bool = False
    history_initialized: bool = False
    source_key: str | None = Field(default=None,max_length=200)

    @field_validator('display_name', 'zalo_group_name')
    @classmethod
    def normalized_name(cls, value):
        value = group_name(value)
        if not value:
            raise ValueError('EMPTY_GROUP_NAME')
        return value

    @model_validator(mode='after')
    def session_required(self):
        if self.tracking_enabled and not self.tracking_session_id:
            raise ValueError('TRACKING_SESSION_REQUIRED')
        return self


class RecoverySpec(StrictModel):
    request_id: str = Field(pattern=r'^[0-9a-f]{32}$')
    group_id: str
    source_key: str
    zalo_group_name: str
    expected_row_id: str | None = None
    revision: int = Field(ge=1)
    targets: list[DeletionRule] = Field(min_length=1, max_length=100)

    @model_validator(mode='after')
    def scoped_targets(self):
        if any(t.group_id!=self.group_id or t.recovery_request_id!=self.request_id or t.state!='purged' for t in self.targets):
            raise ValueError('INVALID_RECOVERY_SCOPE')
        return self


class RecoveryStatus(StrictModel):
    request_id: str
    state: Literal['QUEUED','RUNNING','SCANNED','ERROR']
    found_ids: list[str] = Field(default_factory=list, max_length=100)
    last_error_code: str | None = None


class RuntimeConfig(StrictModel):
    schema_version: Literal[1] = 1
    collector_id: str
    revision: str
    groups: list[GroupSpec]
    recoveries: list[RecoverySpec] = Field(default_factory=list)

    @model_validator(mode='after')
    def unique_groups(self):
        if len({g.group_id for g in self.groups})!=len(self.groups):
            raise ValueError('DUPLICATE_GROUP_ID')
        return self


class PadGroupContext(StrictModel):
    group_id: str
    group_name: str
    expected_row_id: str | None = None
    blocked_identities: list[BlockedIdentity] = Field(default_factory=list)


class PadJob(StrictModel):
    schema_version: Literal[1] = 1
    job_id: str = Field(pattern=r'^[0-9a-f-]{36}$')
    operation: Literal['watch','navigate','validate','bottom','up','scan']
    deadline: float = Field(gt=0)
    group_id: str | None = None
    revision: int | None = None
    tracking_session_id: str | None = None
    verification_request_id: str | None = None
    config: PadGroupContext | None = None
    groups: list[GroupSpec] = Field(default_factory=list)
    deletion_version: str = ''
    recovery_request_id: str | None = None

    @model_validator(mode='after')
    def group_context(self):
        if self.operation!='watch' and (not self.config or self.config.group_id!=self.group_id or not self.revision):
            raise ValueError('GROUP_CONTEXT_REQUIRED')
        return self


class GroupStatus(StrictModel):
    group_id: str
    revision: int = Field(ge=1)
    tracking_session_id: str | None = None
    verification_request_id: str | None = None
    state: Literal['PENDING', 'VERIFYING', 'VERIFIED', 'STARTING', 'BACKFILLING', 'TRACKING', 'WAITING', 'PAUSED', 'ERROR']
    verified: bool = False
    observed_row_id: str | None = Field(default=None, max_length=512, pattern=r'^group-item-\S+$')
    effective_started_at: datetime | None = None
    last_scan_at: datetime | None = None
    last_error_code: str | None = Field(default=None, max_length=100, pattern=r'^[A-Z0-9_]+$')
    possible_gap: bool = False
    lag_seconds: float | None = Field(default=None, ge=0)
    outbox_pending: int = Field(default=0, ge=0)
    oldest_pending_seconds: float | None = Field(default=None, ge=0)
    initial_history_count: int | None = Field(default=None, ge=0, le=50)
    initial_history_target: int = Field(default=50, ge=1, le=50)
    initial_history_reason: str | None = Field(default=None, max_length=100)
    next_run_at: datetime | None = None
    last_run_new_count: int = Field(default=0, ge=0)

    @field_validator('effective_started_at', 'last_scan_at', 'next_run_at')
    @classmethod
    def aware(cls, value):
        return Heartbeat.timezone_required(value)


class RuntimeReport(StrictModel):
    schema_version: Literal[1] = 1
    collector_id: str
    config_revision: str
    pad_state: Literal['RUNNING', 'WAITING', 'STALE', 'NOT_STARTED', 'STOPPED', 'ERROR']
    last_pad_at: datetime | None = None
    groups: list[GroupStatus] = Field(default_factory=list, max_length=500)
    recoveries: list[RecoveryStatus] = Field(default_factory=list, max_length=200)
    next_run_at: datetime | None = None
    schedule_seconds: int = Field(default=120, ge=1)
    launcher_error: str | None = None

    @field_validator('last_pad_at','next_run_at')
    @classmethod
    def aware(cls, value):
        return Heartbeat.timezone_required(value)
