# PROMPT: Generate functional error detection checks verification routines 
# ensuring queue length violations successfully trigger CRITICAL alerts.
# CHANGES MADE: Populates large event sets to deliberately trip threshold limits.

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_billing_queue_spike_anomaly_trigger():
    # Flood the channel to simulate heavy checkout congestion
    congested_payload = []
    for i in range(20):
        congested_payload.append({
            "event_id": f"evt-idx-mapping-{i}",
            "store_id": "STORE_BLR_002",
            "camera_id": "CAM_BILLING_01",
            "visitor_id": f"VIS_ANOM_{i}",
            "event_type": "BILLING_QUEUE_JOIN",
            "timestamp": "2026-03-03T14:30:00Z",
            "dwell_ms": 12000,
            "is_staff": False,
            "confidence": 0.96,
            "metadata": {"session_seq": 3}
        })
        
    client.post("/events/ingest", json=congested_payload)
    
    response = client.get("/stores/STORE_BLR_002/anomalies")
    assert response.status_code == 200
    anomalies = response.json()
    
    assert any(a["type"] == "BILLING_QUEUE_SPIKE" for a in anomalies)
    assert anomalies[0]["severity"] == "CRITICAL"