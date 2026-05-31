# PROMPT: Build test suites tracking API ingestion idempotency limits.
# Ensure identical event payloads do not write duplicate objects to memory.
# CHANGES MADE: Integrated explicit loops sending duplicate payloads back-to-back.

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.storage import datastore

client = TestClient(app)

def test_idempotent_ingestion_handling():
    shared_uuid = "duplicate-uuid-v4-specification-001"
    payload = [{
        "event_id": shared_uuid,
        "store_id": "STORE_BLR_002",
        "camera_id": "CAM_ENTRY_01",
        "visitor_id": "VIS_IDEMP01",
        "event_type": "ZONE_ENTER",
        "timestamp": "2026-03-03T14:22:10Z",
        "zone_id": "SKINCARE",
        "dwell_ms": 0,
        "is_staff": False,
        "confidence": 0.91,
        "metadata": {"session_seq": 2}
    }]
    
    # First transmission writes successfully
    r1 = client.post("/events/ingest", json=payload)
    assert r1.status_code == 200
    
    # Second transmission is safely deduplicated by event_id (Part C Requirement)
    r2 = client.post("/events/ingest", json=payload)
    assert r2.status_code == 200
    
    events_stored = datastore.get_store_events("STORE_BLR_002")
    assert len(events_stored) == 1