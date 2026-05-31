from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator


EVENT_TYPES = {
    "ENTRY",
    "EXIT",
    "ZONE_ENTER",
    "ZONE_EXIT",
    "ZONE_DWELL",
    "BILLING_QUEUE_JOIN",
    "BILLING_QUEUE_ABANDON",
    "REENTRY",
}


def make_event(
    *,
    store_id: str,
    camera_id: str,
    visitor_id: str,
    event_type: str,
    timestamp: datetime,
    zone_id: str | None = None,
    dwell_ms: int = 0,
    is_staff: bool = False,
    confidence: float = 0.85,
    queue_depth: int | None = None,
    sku_zone: str | None = None,
    session_seq: int = 1,
    source: str = "pipeline",
    track_id: str | None = None,
    anomaly_hint: str | None = None,
) -> dict:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"unknown event type {event_type}")
    return {
        "event_id": str(uuid.uuid4()),
        "store_id": store_id,
        "camera_id": camera_id,
        "visitor_id": visitor_id,
        "event_type": event_type,
        "timestamp": timestamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "zone_id": zone_id,
        "dwell_ms": dwell_ms,
        "is_staff": is_staff,
        "confidence": round(max(0.0, min(1.0, confidence)), 3),
        "metadata": {
            "queue_depth": queue_depth,
            "sku_zone": sku_zone,
            "session_seq": session_seq,
            "source": source,
            "track_id": track_id,
            "anomaly_hint": anomaly_hint,
        },
    }


def write_jsonl(events: Iterator[dict], output_path: Path) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output_path.open("w", encoding="utf-8") as fh:
        for event in events:
            fh.write(json.dumps(event, separators=(",", ":")) + "\n")
            count += 1
    return count


def sample_timeline(store_id: str = "STORE_BLR_002", start: datetime | None = None) -> Iterator[dict]:
    """Deterministic mini-stream used when raw clips are unavailable in review."""
    start = start or datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=20)
    zones = ["SKINCARE", "MOISTURISER", "FRAGRANCE", "BILLING"]
    for idx in range(1, 31):
        visitor = f"VIS_{idx:04d}"
        camera = "CAM_ENTRY_01"
        base = start + timedelta(seconds=idx * 32)
        is_staff = idx in {7, 14, 21}
        confidence = 0.72 if idx in {5, 19} else 0.91
        yield make_event(
            store_id=store_id,
            camera_id=camera,
            visitor_id=visitor,
            event_type="ENTRY",
            timestamp=base,
            is_staff=is_staff,
            confidence=confidence,
            session_seq=1,
            track_id=f"T{idx:04d}",
        )
        if idx == 12:
            yield make_event(
                store_id=store_id,
                camera_id=camera,
                visitor_id=visitor,
                event_type="REENTRY",
                timestamp=base + timedelta(minutes=4),
                confidence=0.78,
                session_seq=2,
                track_id=f"T{idx:04d}",
            )
        zone = zones[idx % 3]
        yield make_event(
            store_id=store_id,
            camera_id="CAM_FLOOR_01",
            visitor_id=visitor,
            event_type="ZONE_ENTER",
            timestamp=base + timedelta(seconds=40),
            zone_id=zone,
            is_staff=is_staff,
            confidence=confidence,
            sku_zone=zone,
            session_seq=2,
            track_id=f"T{idx:04d}",
        )
        yield make_event(
            store_id=store_id,
            camera_id="CAM_FLOOR_01",
            visitor_id=visitor,
            event_type="ZONE_DWELL",
            timestamp=base + timedelta(seconds=75),
            zone_id=zone,
            dwell_ms=30000 + (idx % 5) * 15000,
            is_staff=is_staff,
            confidence=confidence,
            sku_zone=zone,
            session_seq=3,
            track_id=f"T{idx:04d}",
        )
        if idx % 3 != 0:
            depth = 2 + idx % 8
            yield make_event(
                store_id=store_id,
                camera_id="CAM_BILLING_01",
                visitor_id=visitor,
                event_type="BILLING_QUEUE_JOIN",
                timestamp=base + timedelta(minutes=3),
                zone_id="BILLING",
                is_staff=is_staff,
                confidence=confidence,
                queue_depth=depth,
                sku_zone="CHECKOUT",
                session_seq=4,
                anomaly_hint="queue_pressure" if depth >= 6 else None,
                track_id=f"T{idx:04d}",
            )
        if idx % 10 == 0:
            yield make_event(
                store_id=store_id,
                camera_id="CAM_BILLING_01",
                visitor_id=visitor,
                event_type="BILLING_QUEUE_ABANDON",
                timestamp=base + timedelta(minutes=5),
                zone_id="BILLING",
                confidence=0.83,
                queue_depth=7,
                sku_zone="CHECKOUT",
                session_seq=5,
                track_id=f"T{idx:04d}",
            )
        yield make_event(
            store_id=store_id,
            camera_id=camera,
            visitor_id=visitor,
            event_type="EXIT",
            timestamp=base + timedelta(minutes=7),
            is_staff=is_staff,
            confidence=confidence,
            session_seq=6,
            track_id=f"T{idx:04d}",
        )
