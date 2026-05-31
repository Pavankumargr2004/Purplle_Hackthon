from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def customer_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if not event.get("is_staff", False)]


class AdvancedRetailFunnelEngine:
    def converted_visitors(
        self,
        store_id: str,
        events: list[dict[str, Any]],
        pos_transactions: list[dict[str, Any]],
    ) -> set[str]:
        billing_events = [
            event
            for event in customer_events(events)
            if event["event_type"] in {"BILLING_QUEUE_JOIN", "ZONE_ENTER", "ZONE_DWELL"}
            and event.get("zone_id") == "BILLING"
        ]
        converted: set[str] = set()
        for txn in pos_transactions:
            if txn["store_id"] != store_id:
                continue
            txn_time = parse_ts(txn["timestamp"])
            lower = txn_time - timedelta(minutes=5)
            candidates = [
                event
                for event in billing_events
                if lower <= parse_ts(event["timestamp"]) <= txn_time and event["visitor_id"] not in converted
            ]
            if candidates:
                candidates.sort(key=lambda event: parse_ts(event["timestamp"]), reverse=True)
                converted.add(candidates[0]["visitor_id"])
        return converted

    def compute_store_funnel(
        self,
        store_id: str,
        events: list[dict[str, Any]],
        pos_transactions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        customers = customer_events(events)
        entries = {event["visitor_id"] for event in customers if event["event_type"] in {"ENTRY", "REENTRY"}}
        zone_visits = {
            event["visitor_id"]
            for event in customers
            if event["event_type"] in {"ZONE_ENTER", "ZONE_DWELL"} and event.get("zone_id") != "BILLING"
        }
        queue_joins = {event["visitor_id"] for event in customers if event["event_type"] == "BILLING_QUEUE_JOIN"}
        purchases = self.converted_visitors(store_id, customers, pos_transactions)

        def dropoff(current: int, prior: int) -> float:
            return round(100 * (1 - current / prior), 2) if prior else 0.0

        stages = [
            {"stage": "entry", "count": len(entries), "dropoff_pct": 0.0},
            {"stage": "zone_visit", "count": len(zone_visits), "dropoff_pct": dropoff(len(zone_visits), len(entries))},
            {
                "stage": "billing_queue",
                "count": len(queue_joins),
                "dropoff_pct": dropoff(len(queue_joins), len(zone_visits)),
            },
            {"stage": "purchase", "count": len(purchases), "dropoff_pct": dropoff(len(purchases), len(queue_joins))},
        ]
        return {"store_id": store_id, "stages": stages}
