import pytest
from .test_b3_lifecycle import setup_user

def test_b5_guardrails(client):
    admin_id, admin_headers = setup_user(client, role="Admin", email="admin_gr@test.com")
    
    client.post("/feature", params={"name": "test_feat3", "value": "a"}, headers=admin_headers)
    resp = client.post("/experiment", params={"feature_name": "test_feat3", "name": "test_exp3", "fraction": 1.0}, json=[{"value": "b", "fraction": 1.0}], headers=admin_headers)
    e_id = resp.json()["id"]

    client.put(f"/experiment/{e_id}/state", params={"state": "REVIEW"}, headers=admin_headers)
    client.put(f"/experiment/{e_id}/state", params={"state": "APPROVED"}, headers=admin_headers)
    client.put(f"/experiment/{e_id}/state", params={"state": "LAUNCHED"}, headers=admin_headers)

    # 1. B5: Create guardrail metric and rule
    # Metric to track errors
    client.post("/metric", params={"eid": e_id, "description": "COUNT(CASE WHEN what='ERROR' THEN 1 END)", "attribution": "ANY"}, headers=admin_headers)
    
    # Add an event type for ERROR just in case
    client.post("/event_type", params={"name": "ERROR", "description": "err"}, headers=admin_headers)
    
    # Add Rule: Stop experiment if ERROR count > 0
    # The condition will be evaluated with `query`
    condition_sql = f"SELECT CASE WHEN COUNT(*) > 0 THEN 1 ELSE 0 END as triggered FROM events e JOIN user_experiments ue ON e.user_id=ue.user_id WHERE e.what='ERROR' AND ue.experiment_id='{e_id}'"
    
    client.post("/rule", params={"condition": condition_sql, "action": f"STOP_EXPERIMENT {e_id}"}, headers=admin_headers)

    # Verify state is LAUNCHED
    assert client.get(f"/experiment/{e_id}", headers=admin_headers).json()["state"] == "LAUNCHED"

    # Send an ERROR event
    viewer_id, viewer_headers = setup_user(client, role="Viewer", email="viewer_gr@test.com")
    resp = client.get("/feature", params={"name": "test_feat3"}, headers=viewer_headers)
    decision_id = resp.json()["decision_id"]

    client.post("/events", json=[{"what": "ERROR", "where": "app", "decision_id": decision_id}], headers=viewer_headers)

    # Verify state is PAUSED due to rule
    assert client.get(f"/experiment/{e_id}", headers=admin_headers).json()["state"] == "PAUSED"


def test_b6_report_filters(client):
    admin_id, admin_headers = setup_user(client, role="Admin", email="admin_b6@test.com")
    
    client.post("/feature", params={"name": "test_feat4", "value": "a"}, headers=admin_headers)
    resp = client.post("/experiment", params={"feature_name": "test_feat4", "name": "test_exp4", "fraction": 1.0}, json=[{"value": "b", "fraction": 1.0}], headers=admin_headers)
    e_id = resp.json()["id"]

    client.put(f"/experiment/{e_id}/state", params={"state": "REVIEW"}, headers=admin_headers)
    client.put(f"/experiment/{e_id}/state", params={"state": "APPROVED"}, headers=admin_headers)
    client.put(f"/experiment/{e_id}/state", params={"state": "LAUNCHED"}, headers=admin_headers)

    client.post("/metric", params={"eid": e_id, "description": "COUNT(CASE WHEN what='CLICK' THEN 1 END)"}, headers=admin_headers)
    client.post("/event_type", params={"name": "CLICK", "description": "clk"}, headers=admin_headers)

    viewer_id, viewer_headers = setup_user(client, role="Viewer", email="viewer_b6@test.com")
    resp = client.get("/feature", params={"name": "test_feat4"}, headers=viewer_headers)
    did = resp.json()["decision_id"]

    # Event 1 (Jan 1)
    client.post("/events", json=[{"what": "CLICK", "where": "app", "decision_id": did, "ts": "2024-01-01T12:00:00"}], headers=viewer_headers)
    
    # Event 2 (Feb 1)
    client.post("/events", json=[{"what": "CLICK", "where": "app", "decision_id": did, "ts": "2024-02-01T12:00:00"}], headers=viewer_headers)

    # Filter with dates
    report = client.get(f"/report/{e_id}", params={"from_ts": "2024-01-01", "to_ts": "2024-01-31"}, headers=admin_headers).json()
    assert report["variants"][0]["metrics"]["COUNT(CASE WHEN what='CLICK' THEN 1 END)"]["value"] == 1

    report2 = client.get(f"/report/{e_id}", headers=admin_headers).json()
    assert report2["variants"][0]["metrics"]["COUNT(CASE WHEN what='CLICK' THEN 1 END)"]["value"] == 2
