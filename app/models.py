from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EventType(str, Enum):
    ENTRY = "ENTRY"
    EXIT = "EXIT"
    ZONE_ENTER = "ZONE_ENTER"
    ZONE_EXIT = "ZONE_EXIT"
    ZONE_DWELL = "ZONE_DWELL"
    BILLING_QUEUE_JOIN = "BILLING_QUEUE_JOIN"
    BILLING_QUEUE_ABANDON = "BILLING_QUEUE_ABANDON"
    REENTRY = "REENTRY"


class EventMetadata(BaseModel):
    queue_depth: int | None = None
    sku_zone: str | None = None
    session_seq: int = Field(ge=1)
    source: str | None = None
    track_id: str | None = None
    anomaly_hint: str | None = None


class StoreEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1, max_length=128)
    store_id: str = Field(min_length=1, max_length=64)
    camera_id: str = Field(min_length=1, max_length=64)
    visitor_id: str = Field(min_length=1, max_length=64)
    event_type: EventType
    timestamp: datetime
    zone_id: str | None = None
    dwell_ms: int = Field(ge=0)
    is_staff: bool
    confidence: float = Field(ge=0.0, le=1.0)
    metadata: EventMetadata

    @field_validator("timestamp")
    @classmethod
    def normalise_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("timestamp must include timezone")
        return value.astimezone(timezone.utc)

    @field_validator("zone_id")
    @classmethod
    def zone_required_for_zone_events(cls, value: str | None, info: Any) -> str | None:
        event_type = info.data.get("event_type")
        if event_type in {EventType.ZONE_ENTER, EventType.ZONE_EXIT, EventType.ZONE_DWELL} and not value:
            raise ValueError("zone_id is required for zone events")
        return value


class IngestRequest(BaseModel):
    events: list[dict[str, Any]] = Field(min_length=1, max_length=500)


class EventError(BaseModel):
    index: int
    event_id: str | None
    error: str


class IngestResponse(BaseModel):
    accepted: int
    duplicate: int
    rejected: int
    errors: list[EventError]


class FunnelStage(BaseModel):
    stage: Literal["entry", "zone_visit", "billing_queue", "purchase"]
    count: int
    dropoff_pct: float


class Anomaly(BaseModel):
    type: str
    severity: Literal["INFO", "WARN", "CRITICAL"]
    store_id: str
    metric: str
    observed: float
    expected: float | None = None
    suggested_action: str
    evidence: dict[str, Any]
