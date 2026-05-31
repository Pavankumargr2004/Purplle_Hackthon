# PROMPT: Write tests for conversion metrics where staff are excluded and POS transactions are correlated to billing-zone presence within a five-minute window.
# CHANGES MADE: Added a re-entry visitor and an all-staff edge case so the tests match the challenge's failure modes instead of only the happy path.

from datetime import datetime, timezone
from uuid import uuid4

from app.storage import connect, insert_pos


def make_event(visitor, event_type, minute, zone_id=None, is_staff=False, seq=1):
    return {
        "event_id": str(uuid4()),
        "store_id": "STORE_BLR_002",
        "camera_id": "CAM_TEST",
        "visitor_id": visitor,
        "event_type": event_type,
        "timestamp": datetime(2099, 1, 1, 10, minute, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z"),
        "zone_id": zone_id,
        "dwell_ms": 45000 if event_type == "ZONE_DWELL" else 0,
        "is_staff": is_staff,
        "confidence": 0.88,
        "metadata": {"queue_depth": 2 if event_type == "BILLING_QUEUE_JOIN" else None, "sku_zone": zone_id, "session_seq": seq},
    }


def test_metrics_exclude_staff_and_correlate_purchase(client):
    events = [
        make_event("VIS_A", "ENTRY", 0),
        make_event("VIS_A", "ZONE_ENTER", 1, "SKINCARE", seq=2),
        make_event("VIS_A", "BILLING_QUEUE_JOIN", 3, "BILLING", seq=3),
        make_event("VIS_A", "REENTRY", 4, seq=4),
        make_event("VIS_STAFF", "ENTRY", 1, is_staff=True),
        make_event("VIS_STAFF", "BILLING_QUEUE_JOIN", 3, "BILLING", is_staff=True),
    ]
    assert client.post("/events/ingest", json={"events": events}).json()["accepted"] == 6
    with connect() as conn:
        insert_pos(
            conn,
            [
                {
                    "store_id": "STORE_BLR_002",
                    "transaction_id": "TXN_A",
                    "timestamp": "2099-01-01T10:06:00Z",
                    "basket_value_inr": 1200,
                }
            ],
        )

    metrics = client.get("/stores/STORE_BLR_002/metrics").json()
    funnel = client.get("/stores/STORE_BLR_002/funnel").json()

    assert metrics["unique_visitors"] == 1
    assert metrics["converted_visitors"] == 1
    assert metrics["conversion_rate"] == 1.0
    assert funnel["stages"][0]["count"] == 1
    assert funnel["stages"][-1]["count"] == 1


def test_all_staff_clip_returns_zero_customer_metrics(client):
    events = [make_event("STAFF_1", "ENTRY", 0, is_staff=True), make_event("STAFF_1", "ZONE_ENTER", 1, "BILLING", True)]
    client.post("/events/ingest", json={"events": events})

    metrics = client.get("/stores/STORE_BLR_002/metrics").json()

    assert metrics["unique_visitors"] == 0
    assert metrics["conversion_rate"] == 0.0
