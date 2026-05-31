# PROMPT: Generate pytest test definitions checking frame ingestion boundaries 
# for a tracking pipeline. Ensure mock shapes match store event formats.
# CHANGES MADE: Tied explicitly to test client request calls.

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_pipeline_ingest_schema_compliance():
    valid_payload = [{
        "event_id": "a4b2c8d1-1234-5678-1234-abcdef123456",
        "store_id": "STORE_BLR_002",
        "camera_id": "CAM_ENTRY_01",
        "visitor_id": "VIS_TEST99",
        "event_type": "ENTRY",
        "timestamp": "2026-03-03T14:22:10Z",
        "dwell_ms": 0,
        "is_staff": False,
        "confidence": 0.95,
        "metadata": {"session_seq": 1}
    }]
    response = client.post("/events/ingest", json=valid_payload)
    assert response.status_code == 200
    assert response.json()["processed_records"] == 1