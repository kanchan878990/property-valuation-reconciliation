import pytest
from fastapi.testclient import TestClient
from src.api.main import app
from src.db.connection import reset_db, init_db, get_db_context
from src.db.models import PropertyReconciledState, AuditLog, EventRecord
from src.ml.models import ModelRegistry

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_and_teardown():
    """Reset database before each test to guarantee test isolation and determinism."""
    reset_db()
    ModelRegistry.get_instance()
    yield
    reset_db()


def test_event_ingestion_success():
    """Verify 201 Created and successful reconciliation on a valid event."""
    payload = {
        "property_id": "TEST-PROP-01",
        "source": "MLS",
        "timestamp": "2026-08-16T12:00:00Z",
        "features": {
            "sqft": 2000,
            "bedrooms": 3,
            "bathrooms": 2.0,
            "lot_size": 4000,
            "year_built": 2000,
            "condition_score": 7,
            "garage_spaces": 2,
            "has_pool": 0,
            "zip_code": "94103"
        },
        "valuation": 950000.0
    }

    response = client.post("/events", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "success"
    assert data["property_id"] == "TEST-PROP-01"
    assert data["valuation"] > 0
    assert data["confidence_score"] > 0
    assert "new event" in data["reason"]

    # Verify state via GET /properties/{id}
    state_resp = client.get("/properties/TEST-PROP-01")
    assert state_resp.status_code == 200
    state = state_resp.json()
    assert state["property_id"] == "TEST-PROP-01"
    assert state["version"] == 1


def test_duplicate_event_rejection():
    """Verify 409 Conflict when submitting an identical event (same property_id + source + timestamp)."""
    payload = {
        "property_id": "TEST-PROP-DUP",
        "source": "Zillow",
        "timestamp": "2026-08-16T10:00:00Z",
        "features": {"sqft": 1800, "bedrooms": 3, "bathrooms": 2, "zip_code": "94103"},
        "valuation": 850000.0
    }

    # First ingestion -> 201
    resp1 = client.post("/events", json=payload)
    assert resp1.status_code == 201

    # Second ingestion -> 409 Conflict
    resp2 = client.post("/events", json=payload)
    assert resp2.status_code == 409
    assert "Duplicate event already exists" in resp2.json()["detail"]


def test_malformed_event_rejection():
    """Verify 400 Bad Request on missing fields or invalid format."""
    # Missing property_id
    resp = client.post("/events", json={
        "source": "MLS",
        "timestamp": "2026-08-16T10:00:00Z",
        "valuation": 500000.0
    })
    assert resp.status_code == 422 or resp.status_code == 400

    # Missing valuation
    resp2 = client.post("/events", json={
        "property_id": "P1",
        "source": "MLS",
        "timestamp": "2026-08-16T10:00:00Z"
    })
    assert resp2.status_code == 422 or resp2.status_code == 400

    # Invalid timestamp
    resp3 = client.post("/events", json={
        "property_id": "P1",
        "source": "MLS",
        "timestamp": "not-a-valid-timestamp",
        "valuation": 500000.0,
        "features": {}
    })
    assert resp3.status_code == 400


def test_fresher_timestamp_state_update():
    """Verify that an event with a newer timestamp updates the reconciled state."""
    p_id = "TEST-PROP-UPDATE"
    event1 = {
        "property_id": p_id,
        "source": "Realtor",
        "timestamp": "2026-08-16T08:00:00Z",
        "features": {"sqft": 1500, "bedrooms": 2, "bathrooms": 1, "condition_score": 5, "zip_code": "94103"},
        "valuation": 700000.0
    }
    event2 = {
        "property_id": p_id,
        "source": "Realtor",
        "timestamp": "2026-08-16T09:00:00Z",
        "features": {"sqft": 1500, "bedrooms": 2, "bathrooms": 1, "condition_score": 8, "zip_code": "94103"},
        "valuation": 780000.0
    }

    resp1 = client.post("/events", json=event1)
    assert resp1.status_code == 201
    val1 = resp1.json()["valuation"]

    resp2 = client.post("/events", json=event2)
    assert resp2.status_code == 201
    val2 = resp2.json()["valuation"]
    assert resp2.json()["version"] == 2
    assert "fresher timestamp" in resp2.json()["reason"]
    assert val2 != val1


def test_out_of_order_event_retained():
    """Verify that an out-of-order event with an older timestamp and equal confidence does NOT overwrite newer state."""
    p_id = "TEST-PROP-OOO"
    
    # Newer event arrives first
    event_newer = {
        "property_id": p_id,
        "source": "MLS",
        "timestamp": "2026-08-16T11:00:00Z",
        "features": {"sqft": 2200, "bedrooms": 3, "bathrooms": 2, "condition_score": 8, "zip_code": "94103"},
        "valuation": 1100000.0
    }
    # Older event arrives later
    event_older = {
        "property_id": p_id,
        "source": "MLS",
        "timestamp": "2026-08-16T09:00:00Z",
        "features": {"sqft": 2200, "bedrooms": 3, "bathrooms": 2, "condition_score": 5, "zip_code": "94103"},
        "valuation": 950000.0
    }

    client.post("/events", json=event_newer)
    state_before = client.get(f"/properties/{p_id}").json()

    resp_older = client.post("/events", json=event_older)
    assert resp_older.status_code == 201
    assert "retained prior state" in resp_older.json()["reason"]

    state_after = client.get(f"/properties/{p_id}").json()
    # State should remain unchanged from newer event
    assert state_after["valuation"] == state_before["valuation"]
    assert state_after["event_timestamp"] == state_before["event_timestamp"]


def test_audit_trail_endpoint():
    """Verify GET /audit?property_id={id} returns full decision trail."""
    p_id = "TEST-PROP-AUDIT"
    event1 = {
        "property_id": p_id,
        "source": "Zillow",
        "timestamp": "2026-08-16T08:00:00Z",
        "features": {"sqft": 1700, "bedrooms": 3, "bathrooms": 2, "zip_code": "94103"},
        "valuation": 800000.0
    }
    event2 = {
        "property_id": p_id,
        "source": "MLS",
        "timestamp": "2026-08-16T08:30:00Z",
        "features": {"sqft": 1700, "bedrooms": 3, "bathrooms": 2, "zip_code": "94103"},
        "valuation": 830000.0
    }

    client.post("/events", json=event1)
    client.post("/events", json=event2)

    audit_resp = client.get(f"/audit?property_id={p_id}")
    assert audit_resp.status_code == 200
    logs = audit_resp.json()
    assert len(logs) == 2
    assert logs[0]["property_id"] == p_id
    assert logs[0]["source"] == "Zillow"
    assert logs[1]["source"] == "MLS"
    assert logs[0]["confidence_score"] > 0
    assert logs[0]["model_used"] != ""


def test_source_accuracy_tie_breaker():
    """Verify that when timestamps and confidence are identical, the source with higher historical accuracy wins."""
    p_id = "TEST-PROP-TIE"
    # Event 1: Zillow (Accuracy: 0.80)
    event1 = {
        "property_id": p_id,
        "source": "Zillow",
        "timestamp": "2026-08-16T12:00:00Z",
        "features": {"sqft": 1800, "bedrooms": 3, "bathrooms": 2, "condition_score": 7, "zip_code": "94103"},
        "valuation": 850000.0
    }
    # Event 2: MLS (Accuracy: 0.95) with same timestamp
    event2 = {
        "property_id": p_id,
        "source": "MLS",
        "timestamp": "2026-08-16T12:00:00Z",
        "features": {"sqft": 1800, "bedrooms": 3, "bathrooms": 2, "condition_score": 7, "zip_code": "94103"},
        "valuation": 900000.0
    }

    client.post("/events", json=event1)
    resp2 = client.post("/events", json=event2)

    assert resp2.status_code == 201
    assert "higher historical accuracy" in resp2.json()["reason"]
    
    state = client.get(f"/properties/{p_id}").json()
    assert state["source"] == "MLS"


def test_replay_determinism_consistency():
    """Verify that submitting the same sequence in order reproduces the exact same state and audit history."""
    events = [
        {"property_id": "P-DET-1", "source": "Zillow", "timestamp": "2026-08-16T08:00:00Z", "valuation": 500000.0, "features": {"sqft": 1200, "bedrooms": 2, "bathrooms": 1, "zip_code": "94103"}},
        {"property_id": "P-DET-1", "source": "Realtor", "timestamp": "2026-08-16T08:30:00Z", "valuation": 520000.0, "features": {"sqft": 1200, "bedrooms": 2, "bathrooms": 1, "zip_code": "94103"}},
    ]

    # Run 1
    for ev in events:
        client.post("/events", json=ev)
    state1 = client.get("/properties/P-DET-1").json()
    audit1 = client.get("/audit?property_id=P-DET-1").json()

    # Reset
    reset_db()

    # Run 2
    for ev in events:
        client.post("/events", json=ev)
    state2 = client.get("/properties/P-DET-1").json()
    audit2 = client.get("/audit?property_id=P-DET-1").json()

    assert state1["valuation"] == state2["valuation"]
    assert state1["source"] == state2["source"]
    assert state1["model_used"] == state2["model_used"]
    assert state1["confidence_score"] == state2["confidence_score"]
    assert len(audit1) == len(audit2)
    assert audit1[0]["reason"] == audit2[0]["reason"]
    assert audit1[1]["reason"] == audit2[1]["reason"]


def test_model_drift_monitoring_and_retraining():
    """Verify drift metrics endpoint, drift simulation trigger, and model retraining."""
    # Check default drift status
    resp = client.get("/drift")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ["HEALTHY", "NORMAL"]
    assert data["rolling_mae"] > 0

    # Simulate drift event
    sim_resp = client.post("/drift/simulate?severity=moderate")
    assert sim_resp.status_code == 200
    drift_data = sim_resp.json()["drift_metrics"]
    assert drift_data["sample_count"] > 0

    # Trigger retraining
    retrain_resp = client.post("/models/retrain")
    assert retrain_resp.status_code == 200
    assert "LinearRegression" in retrain_resp.json()["models"]


def test_property_time_travel_history():
    """Verify /properties/{id}/history returns full chronological history of events and audits."""
    p_id = "TEST-PROP-HISTORY"
    event1 = {"property_id": p_id, "source": "Zillow", "timestamp": "2026-08-16T08:00:00Z", "valuation": 600000.0, "features": {"sqft": 1400, "bedrooms": 2, "bathrooms": 1, "zip_code": "94103"}}
    event2 = {"property_id": p_id, "source": "MLS", "timestamp": "2026-08-16T09:00:00Z", "valuation": 650000.0, "features": {"sqft": 1400, "bedrooms": 2, "bathrooms": 1, "zip_code": "94103"}}

    client.post("/events", json=event1)
    client.post("/events", json=event2)

    hist_resp = client.get(f"/properties/{p_id}/history")
    assert hist_resp.status_code == 200
    hist = hist_resp.json()
    assert hist["property_id"] == p_id
    assert hist["event_count"] == 2
    assert hist["audit_count"] == 2
    assert len(hist["audit_trail"]) == 2


def test_edge_case_midnight_timestamp_transition():
    """Verify state transition across midnight date boundary (23:59:59Z -> 00:00:01Z)."""
    p_id = "TEST-PROP-MIDNIGHT"
    event_pre_midnight = {
        "property_id": p_id,
        "source": "MLS",
        "timestamp": "2026-08-16T23:59:59Z",
        "valuation": 1500000.0,
        "features": {"sqft": 2500, "bedrooms": 4, "bathrooms": 3, "condition_score": 8, "zip_code": "94114"}
    }
    event_post_midnight = {
        "property_id": p_id,
        "source": "MLS",
        "timestamp": "2026-08-17T00:00:01Z",
        "valuation": 1520000.0,
        "features": {"sqft": 2500, "bedrooms": 4, "bathrooms": 3, "condition_score": 9, "zip_code": "94114"}
    }

    resp1 = client.post("/events", json=event_pre_midnight)
    assert resp1.status_code == 201

    resp2 = client.post("/events", json=event_post_midnight)
    assert resp2.status_code == 201
    assert "fresher timestamp" in resp2.json()["reason"]

    state = client.get(f"/properties/{p_id}").json()
    assert state["version"] == 2
    assert "2026-08-17" in state["event_timestamp"]


def test_edge_case_late_arriving_event():
    """Verify late arriving event resolution."""
    p_id = "TEST-PROP-LATE"
    # Event ingested at 10:00
    event_main = {
        "property_id": p_id,
        "source": "Realtor",
        "timestamp": "2026-08-16T10:00:00Z",
        "valuation": 900000.0,
        "features": {"sqft": 1800, "bedrooms": 3, "bathrooms": 2, "condition_score": 7, "zip_code": "94103"}
    }
    client.post("/events", json=event_main)

    # Late event with timestamp 08:00 arrives at 11:00
    event_late = {
        "property_id": p_id,
        "source": "Realtor",
        "timestamp": "2026-08-16T08:00:00Z",
        "valuation": 880000.0,
        "features": {"sqft": 1800, "bedrooms": 3, "bathrooms": 2, "condition_score": 7, "zip_code": "94103"}
    }
    resp_late = client.post("/events", json=event_late)
    assert resp_late.status_code == 201
    assert "retained prior state" in resp_late.json()["reason"]

    state = client.get(f"/properties/{p_id}").json()
    assert "10:00:00" in state["event_timestamp"]



