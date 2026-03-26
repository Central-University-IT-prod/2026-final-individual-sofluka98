import pytest
import uuid
from src.utils import query
import bcrypt

def setup_user(client, role="Admin", email="admin@example.com"):
    user_id = str(uuid.uuid4())
    pw_hash = bcrypt.hashpw(b"pass123", bcrypt.gensalt())
    query(
        "INSERT INTO users (id, email, password_hash, role) VALUES (:id, :email, :pw, :role)",
        id=user_id, email=email, pw=pw_hash, role=role
    )
    resp = client.post("/auth", params={"email": email, "password": "pass123"})
    token = resp.json()["token"]
    return user_id, {"Authorization": f"Bearer {token}"}

def test_b3_experiment_lifecycle(client):
    admin_id, admin_headers = setup_user(client, role="Admin", email="admin@test.com")
    exp_id, exp_headers = setup_user(client, role="Experimenter", email="exp@test.com")
    viewer_id, viewer_headers = setup_user(client, role="Viewer", email="view@test.com")
    
    # 1. Provide Feature
    client.post("/feature", params={"name": "test_feat", "value": "a"}, headers=admin_headers)
    
    # 2. Add Experiment
    resp = client.post(
        "/experiment",
        params={"feature_name": "test_feat", "name": "test_exp", "fraction": 1.0},
        json=[{"value": "b", "fraction": 0.5}, {"value": "c", "fraction": 0.5}],
        headers=exp_headers
    )
    assert resp.status_code == 200
    e_id = resp.json()["id"]

    # Check state is DRAFT
    assert client.get(f"/experiment/{e_id}", headers=exp_headers).json()["state"] == "DRAFT"
    
    # 3. Viewer attempts to transition to REVIEW (should fail)
    assert client.put(f"/experiment/{e_id}/state", params={"state": "REVIEW"}, headers=viewer_headers).status_code in [401, 403]
    
    # 4. Owner transitions to REVIEW
    assert client.put(f"/experiment/{e_id}/state", params={"state": "REVIEW"}, headers=exp_headers).status_code == 200
    
    # 5. Approve logic
    # Owner tries to approve (he is not an admin nor approver) -> should fail or score not bumped enough
    client.put(f"/experiment/{e_id}/state", params={"state": "APPROVED"}, headers=exp_headers)
    # state should still be REVIEW because insufficient score
    assert client.get(f"/experiment/{e_id}", headers=exp_headers).json()["state"] == "REVIEW"

    # Admin approves
    resp = client.put(f"/experiment/{e_id}/state", params={"state": "APPROVED"}, headers=admin_headers)
    assert resp.status_code == 200
    
    # Check state is APPROVED now since admin gives 2 points
    assert client.get(f"/experiment/{e_id}", headers=exp_headers).json()["state"] == "APPROVED"
    
    # 6. Launch
    assert client.put(f"/experiment/{e_id}/state", params={"state": "LAUNCHED"}, headers=admin_headers).status_code == 200
    assert client.get(f"/experiment/{e_id}", headers=exp_headers).json()["state"] == "LAUNCHED"

    # 7. Add metrics while LAUNCHED
    resp = client.post("/metric", params={"eid": e_id, "description": "SUM(1)", "attribution": "ANY"}, headers=admin_headers)
    assert resp.status_code == 200
    
    # 8. Complete with B6 decision
    resp = client.post(f"/experiment/{e_id}/decision", json={"outcome": "rollout", "justification": "Looks good"}, headers=admin_headers)
    assert resp.status_code == 200
    
    final_exp = client.get(f"/experiment/{e_id}", headers=exp_headers).json()
    assert final_exp["state"] == "COMPLETED"
    assert final_exp["outcome"] == "rollout"
    assert final_exp["justification"] == "Looks good"
