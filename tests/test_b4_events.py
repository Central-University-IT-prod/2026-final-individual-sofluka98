import pytest
import time
from .test_b3_lifecycle import setup_user

def test_b4_events_validation(client):
    user_id, headers = setup_user(client, role="Viewer", email="viewer4@test.com")
    
    # Send unknown event type
    resp = client.post("/events", json=[{"what": "UNKNOWN", "where": "app"}], headers=headers)
    assert resp.status_code == 200
    assert resp.json()["processed"] == 0
    assert "Unknown event type" in resp.json()["errors"][0]["error"]

    # Send missing required param event
    # First we need to ensure CONVERSION has required params or create one
    admin_id, admin_headers = setup_user(client, role="Admin", email="admin4@test.com")
    client.post("/event_type", params={"name": "PURCHASE", "description": "buy", "required_parameters": '{"amount": "int"}'}, headers=admin_headers)

    resp = client.post("/events", json=[{"what": "PURCHASE", "where": "app"}], headers=headers)
    assert resp.status_code == 200
    assert resp.json()["processed"] == 0
    assert "Missing required parameters" in resp.json()["errors"][0]["error"]

    # Send valid event
    resp = client.post("/events", json=[{"what": "PURCHASE", "where": "app", "parameters": {"amount": 100}}], headers=headers)
    assert resp.status_code == 200
    assert resp.json()["processed"] == 1

def test_b4_deduplication(client):
    user_id, headers = setup_user(client, role="Viewer", email="viewer4b@test.com")
    ts = "2023-01-01T00:00:00"
    events = [{"what": "EXPOSURE", "where": "home", "ts": ts}]
    
    # Send same event twice
    resp1 = client.post("/events", json=events, headers=headers)
    assert resp1.status_code == 200
    assert resp1.json()["processed"] == 1

    resp2 = client.post("/events", json=events, headers=headers)
    assert resp2.status_code == 200
    assert resp2.json()["processed"] == 0 # Deduplicated because of UNIQUE constraint

def test_b4_attribution(client):
    admin_id, admin_headers = setup_user(client, role="Admin", email="admin_attr@test.com")
    viewer_id, viewer_headers = setup_user(client, role="Viewer", email="viewer_attr@test.com")
    
    # 1. Provide Feature and Experiment
    client.post("/feature", params={"name": "test_feat2", "value": "a"}, headers=admin_headers)
    resp = client.post(
        "/experiment",
        params={"feature_name": "test_feat2", "name": "test_exp2", "fraction": 1.0},
        json=[{"value": "b", "fraction": 1.0}],
        headers=admin_headers
    )
    e_id = resp.json()["id"]

    # LAUNCH the experiment
    client.put(f"/experiment/{e_id}/state", params={"state": "REVIEW"}, headers=admin_headers)
    client.put(f"/experiment/{e_id}/state", params={"state": "APPROVED"}, headers=admin_headers)
    client.put(f"/experiment/{e_id}/state", params={"state": "LAUNCHED"}, headers=admin_headers)
    
    # Add metric with CONFIRMED_EXPOSURE attribution
    resp = client.post("/metric", params={"eid": e_id, "description": "COUNT(CASE WHEN what='CONVERSION' THEN 1 END)", "attribution": "CONFIRMED_EXPOSURE"}, headers=admin_headers)
    
    # 2. Get feature (User receives decision_id)
    resp = client.get("/feature", params={"name": "test_feat2"}, headers=viewer_headers)
    decision_id = resp.json()["decision_id"]

    # 3. Send conversion without EXPOSURE
    client.post("/events", json=[{"what": "CONVERSION", "where": "app", "decision_id": decision_id}], headers=viewer_headers)

    # Metric should be 0 because no CONFIRMED_EXPOSURE
    report = client.get(f"/report/{e_id}", headers=viewer_headers).json()
    metrics_data = report["variants"][0]["metrics"]
    m_key = "COUNT(CASE WHEN what='CONVERSION' THEN 1 END)"
    assert metrics_data[m_key]["value"] == 0
    
    # 4. Send EXPOSURE
    client.post("/events", json=[{"what": "EXPOSURE", "where": "app", "decision_id": decision_id}], headers=viewer_headers)
    
    # Metric should now be 1
    report = client.get(f"/report/{e_id}", headers=viewer_headers).json()
    assert report["variants"][0]["metrics"][m_key]["value"] == 1

