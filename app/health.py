from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from app.funnel import parse_ts
from app.storage import datastore

router = APIRouter()


@router.get("/health")
async def get_system_health_status():
    now = datetime.now(timezone.utc)
    stores: dict[str, dict] = {}
    for store_id in datastore.list_store_ids():
        events = datastore.get_store_events(store_id)
        last_seen = max(parse_ts(event["timestamp"]) for event in events) if events else None
        lag = (now - last_seen).total_seconds() if last_seen and last_seen <= now else 0
        stores[store_id] = {
            "last_event_timestamp": last_seen.isoformat().replace("+00:00", "Z") if last_seen else None,
            "lag_seconds": int(lag),
            "status": "STALE_FEED" if lag > 600 else "ACTIVE",
        }
    return {
        "status": "HEALTHY",
        "timestamp": now.isoformat().replace("+00:00", "Z"),
        "stores": stores,
        "feed_alerts": {
            store_id: data["status"] for store_id, data in stores.items() if data["status"] == "STALE_FEED"
        }
        or "ALL_SYSTEMS_OPERATIONAL",
    }
