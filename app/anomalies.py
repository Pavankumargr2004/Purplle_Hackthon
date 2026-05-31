from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter

from app.funnel import AdvancedRetailFunnelEngine, customer_events, parse_ts
from app.storage import datastore

router = APIRouter(prefix="/stores/{id}")
funnel_engine = AdvancedRetailFunnelEngine()


@router.get("/anomalies")
async def detect_store_anomalies(id: str):
    events = customer_events(datastore.get_store_events(id))
    pos = datastore.get_pos_transactions(id)
    anomalies: list[dict] = []
    if not events:
        return anomalies

    latest = max(parse_ts(event["timestamp"]) for event in events)
    recent = [event for event in events if parse_ts(event["timestamp"]) >= latest - timedelta(minutes=30)]
    queue_depth = max(
        [event.get("metadata", {}).get("queue_depth") or 0 for event in recent if event["event_type"] == "BILLING_QUEUE_JOIN"],
        default=0,
    )
    if queue_depth >= 7 or len([event for event in recent if event["event_type"] == "BILLING_QUEUE_JOIN"]) > 15:
        anomalies.append(
            {
                "type": "BILLING_QUEUE_SPIKE",
                "severity": "CRITICAL",
                "store_id": id,
                "metric": "queue_depth",
                "observed": queue_depth,
                "expected": 4,
                "suggested_action": "Open another billing counter or move a floor associate to checkout for the next 15 minutes.",
                "evidence": {"recent_queue_events": len(recent), "window_minutes": 30},
            }
        )

    visitors = {event["visitor_id"] for event in events if event["event_type"] in {"ENTRY", "REENTRY"}}
    converted = funnel_engine.converted_visitors(id, events, pos)
    conversion_rate = len(converted) / len(visitors) if visitors else 0.0
    expected_rate = 0.35
    if len(visitors) >= 10 and conversion_rate < expected_rate * 0.55:
        anomalies.append(
            {
                "type": "CONVERSION_DROP",
                "severity": "WARN",
                "store_id": id,
                "metric": "conversion_rate",
                "observed": round(conversion_rate, 4),
                "expected": expected_rate,
                "suggested_action": "Audit billing wait time and top-zone stockouts before the next traffic peak.",
                "evidence": {"visitors": len(visitors), "converted": len(converted), "baseline": "7-day placeholder"},
            }
        )

    zones = {event["zone_id"] for event in events if event.get("zone_id") and event["event_type"] in {"ZONE_ENTER", "ZONE_DWELL"}}
    recent_zones = {
        event["zone_id"]
        for event in recent
        if event.get("zone_id") and event["event_type"] in {"ZONE_ENTER", "ZONE_DWELL"}
    }
    for zone in sorted(zones - recent_zones):
        anomalies.append(
            {
                "type": "DEAD_ZONE",
                "severity": "INFO",
                "store_id": id,
                "metric": f"{zone}_visits",
                "observed": 0,
                "expected": 1,
                "suggested_action": f"Check visibility, staffing, and shelf availability around {zone}.",
                "evidence": {"zone": zone, "window_minutes": 30},
            }
        )

    return anomalies
