from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter

from app.funnel import AdvancedRetailFunnelEngine, customer_events
from app.storage import datastore

router = APIRouter(prefix="/stores/{id}")
funnel_engine = AdvancedRetailFunnelEngine()


def _zone_dwell(events: list[dict]) -> dict[str, dict]:
    totals: dict[str, dict] = defaultdict(lambda: {"visits": 0, "total_dwell_ms": 0})
    for event in events:
        zone = event.get("zone_id")
        if not zone or zone == "BILLING":
            continue
        if event["event_type"] in {"ZONE_ENTER", "ZONE_DWELL"}:
            totals[zone]["visits"] += 1
            totals[zone]["total_dwell_ms"] += int(event.get("dwell_ms") or 0)
    return {
        zone: {
            "visits": data["visits"],
            "avg_dwell_sec": round((data["total_dwell_ms"] / data["visits"]) / 1000, 2)
            if data["visits"]
            else 0.0,
        }
        for zone, data in totals.items()
    }


@router.get("/metrics")
async def get_realtime_store_metrics(id: str):
    events = datastore.get_store_events(id)
    pos = datastore.get_pos_transactions(id)
    customers = customer_events(events)
    visitors = {event["visitor_id"] for event in customers if event["event_type"] in {"ENTRY", "REENTRY"}}
    converted = funnel_engine.converted_visitors(id, customers, pos)
    queue_events = [event for event in customers if event["event_type"] == "BILLING_QUEUE_JOIN"]
    abandons = {event["visitor_id"] for event in customers if event["event_type"] == "BILLING_QUEUE_ABANDON"}
    avg_confidence = round(sum(event["confidence"] for event in customers) / len(customers), 3) if customers else 0.0

    return {
        "store_id": id,
        "unique_visitors": len(visitors),
        "converted_visitors": len(converted),
        "conversion_rate": round(len(converted) / len(visitors), 4) if visitors else 0.0,
        "avg_dwell_per_zone": _zone_dwell(customers),
        "queue_depth": max(
            [event.get("metadata", {}).get("queue_depth") or 0 for event in queue_events],
            default=0,
        ),
        "abandonment_rate": round(len(abandons) / len(queue_events), 4) if queue_events else 0.0,
        "data_confidence": "HIGH" if len(visitors) >= 20 and avg_confidence >= 0.7 else "LOW",
        "data_quality": {
            "session_count": len(visitors),
            "avg_confidence": avg_confidence,
            "low_sample": len(visitors) < 20,
        },
    }


@router.get("/funnel")
async def get_conversion_funnel_analytics(id: str):
    return funnel_engine.compute_store_funnel(id, datastore.get_store_events(id), datastore.get_pos_transactions(id))


@router.get("/heatmap")
async def get_zone_intensity_heatmap(id: str):
    events = customer_events(datastore.get_store_events(id))
    stats = _zone_dwell(events)
    max_visits = max([data["visits"] for data in stats.values()], default=1)
    session_count = len({event["visitor_id"] for event in events if event["event_type"] in {"ENTRY", "REENTRY"}})
    return [
        {
            "zone": zone,
            "visits": data["visits"],
            "intensity": int((data["visits"] / max_visits) * 100),
            "avg_dwell_sec": data["avg_dwell_sec"],
            "data_confidence": "HIGH" if session_count >= 20 else "LOW",
        }
        for zone, data in sorted(stats.items())
    ]
