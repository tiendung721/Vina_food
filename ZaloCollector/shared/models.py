from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timezone
from typing import Annotated, Any, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

def iso(value: datetime | None = None) -> str:
    return (value or utcnow()).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n")).strip()

def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def group_name(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())

def observation_time(data: dict) -> datetime | None:
    value = data.get("last_collected_at") or data.get("collected_at")
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value.astimezone(timezone.utc)

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Message(StrictModel):
    event_id: UUID
    group_id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    group_name: str = Field(min_length=1, max_length=300)
    message_type: Literal["text"] = "text"
    frame_id: str | None = Field(default=None, max_length=512, pattern=r"^message-frame_\S+$")
    qid_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    identity_quality: Literal["candidate_qid", "candidate_frame"]
    sender_name: str | None = Field(default=None, max_length=300)
    sender_source: Literal["displayed", "verified_inferred", "unknown"]
    sent_at_candidate: datetime | None = None
    timestamp_source: Literal["frame_id_candidate", "ui_verified", "unknown"]
    display_time: str | None = Field(default=None, max_length=200)
    collected_at: datetime
    last_collected_at: datetime | None = None
    content_raw: str = Field(min_length=1, max_length=32768)
    content_normalized: str = Field(min_length=1, max_length=32768)
    has_quote: bool | None = None
    has_media: bool | None = None
    recovery_request_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')

    @field_validator("content_raw")
    @classmethod
    def text_present(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("EMPTY_TEXT")
        return value

    @field_validator("collected_at", "last_collected_at", "sent_at_candidate")
    @classmethod
    def timezone_required(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("TIMEZONE_REQUIRED")
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode="after")
    def validate_identity(self):
        if not (self.frame_id or self.qid_hash):
            raise ValueError("MISSING_IDENTITY")
        if self.identity_quality == "candidate_qid" and not self.qid_hash:
            raise ValueError("QID_REQUIRED")
        if self.identity_quality == "candidate_frame" and not self.frame_id:
            raise ValueError("FRAME_REQUIRED")
        self.content_normalized = normalize(self.content_raw)
        if not self.content_normalized:
            raise ValueError("EMPTY_TEXT")
        if self.sender_name is None:
            self.sender_source = "unknown"
        self.last_collected_at = max(self.collected_at, self.last_collected_at or self.collected_at)
        return self

class Batch(StrictModel):
    schema_version: Literal[1]
    collector_id: str = Field(min_length=1, max_length=100)
    batch_id: UUID
    messages: list[Any] = Field(min_length=1, max_length=100)

class RawMessage(StrictModel):
    frame_id: str | None = Field(default=None, max_length=512)
    qid: str | None = Field(default=None, max_length=4096)
    sender_name: str | None = Field(default=None, max_length=300)
    sender_source: Literal["displayed", "verified_inferred", "unknown"] = "unknown"
    timestamp_ms: int | None = None
    timestamp_source: Literal["frame_id_candidate", "ui_verified", "unknown"] = "unknown"
    display_time: str | None = Field(default=None, max_length=200)
    content_raw: str = Field(min_length=1, max_length=32768)
    has_quote: bool | None = None
    has_media: bool | None = None

class Diagnostics(StrictModel):
    frame_count: int = Field(ge=0)
    text_count: int = Field(ge=0)
    skipped_non_text: int = Field(ge=0)
    possible_gap: bool = False

class Snapshot(StrictModel):
    schema_version: Literal[1]
    collector_id: str = Field(min_length=1, max_length=100)
    run_id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    sequence: int = Field(ge=0)
    group_id: str = Field(min_length=1, max_length=100)
    group_name: str = Field(min_length=1, max_length=300)
    group_verified: bool
    scan_mode: Literal["initial_backfill", "poll", "catchup", "recovery"]
    collected_at: datetime
    messages: list[Any] = Field(max_length=500)
    diagnostics: Diagnostics
    tracking_session_id: str | None = Field(default=None, max_length=100)
    config_revision: int | None = Field(default=None, ge=1)
    recovery_request_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')

    @field_validator("collected_at")
    @classmethod
    def timezone_required(cls, value: datetime):
        if value.tzinfo is None:
            raise ValueError("TIMEZONE_REQUIRED")
        return value.astimezone(timezone.utc)

class HealthEvent(StrictModel):
    event_id: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=100, pattern=r"^[A-Z0-9_]+$")
    severity: Literal["info", "warning", "error"] = "warning"
    occurred_at: datetime

class Heartbeat(StrictModel):
    schema_version: Literal[1] = 1
    collector_id: str = Field(min_length=1, max_length=100)
    agent_version: str = Field(max_length=100)
    agent_state: Literal["RUNNING", "STOPPED", "ERROR"]
    pad_state: str = Field(max_length=100)
    group_id: str = Field(max_length=100)
    group_verified: bool
    last_scan_at: datetime | None = None
    last_ingest_at: datetime | None = None
    outbox_pending: int = Field(ge=0)
    outbox_dead_letter: int = Field(ge=0)
    diagnostic_count: int = Field(ge=0)
    possible_gap: bool
    last_error_code: str | None = Field(default=None, max_length=100)
    sent_at: datetime
    events: list[HealthEvent] = Field(default_factory=list, max_length=20)

    @field_validator("last_scan_at", "last_ingest_at", "sent_at")
    @classmethod
    def timezone_required(cls, value: datetime | None):
        if value is not None and value.tzinfo is None:
            raise ValueError("TIMEZONE_REQUIRED")
        return value.astimezone(timezone.utc) if value is not None else None

def payload_from_raw(snapshot: Snapshot, raw: Any) -> Message:
    item = RawMessage.model_validate(raw)
    sent = None
    source = item.timestamp_source
    if item.timestamp_ms is not None:
        try:
            candidate = datetime.fromtimestamp(item.timestamp_ms / 1000, timezone.utc)
            if 2000 <= candidate.year <= 2100:
                sent = candidate
            else:
                source = "unknown"
        except (ValueError, OverflowError, OSError):
            source = "unknown"
    return Message(
        event_id=UUID(int=0), group_id=snapshot.group_id, group_name=snapshot.group_name,
        frame_id=item.frame_id or None, qid_hash=digest(item.qid) if item.qid else None,
        identity_quality="candidate_qid" if item.qid else "candidate_frame",
        sender_name=item.sender_name, sender_source=item.sender_source,
        sent_at_candidate=sent, timestamp_source=source if sent else "unknown",
        display_time=item.display_time, collected_at=snapshot.collected_at,
        content_raw=item.content_raw, content_normalized=normalize(item.content_raw),
        has_quote=item.has_quote, has_media=item.has_media, recovery_request_id=snapshot.recovery_request_id,
    )

def compatible(existing: dict, incoming: dict) -> str | None:
    if existing.get("group_id") != incoming.get("group_id"):
        return "IDENTITY_CONFLICT"
    for key in ("qid_hash", "frame_id"):
        if existing.get(key) and incoming.get(key) and existing[key] != incoming[key]:
            return "IDENTITY_CONFLICT"
    if existing.get("content_raw") != incoming.get("content_raw"):
        return "CONTENT_CHANGED"
    return None
