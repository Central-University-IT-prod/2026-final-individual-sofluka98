import pytest
from fastapi.testclient import TestClient

def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_full_experiment_flow(client):
    # 1. Admin login (create admin first)
    # But wait, there are no users initially. 
    # Logic: /auth creates a user. 
    # We need to manually insert an admin or use a backdoor? 
    # The /auth endpoint creates a user with 'Viewer' role by default.
    # We need to upgrade this user to Admin via DB or strict init.
    # Let's use SQL injection (just kidding) or direct DB manipulation helper?
    # Or just use the fact that /role requires Admin. 
    # Chicken and egg problem? 
    # Ah, in real prod, we'd have a migration or seed script.
    # For tests, we can manually insert an Admin user into the test DB.
    
    from src.utils import query
    import uuid
    import bcrypt
    
    admin_id = str(uuid.uuid4())
    pw_hash = bcrypt.hashpw(b"admin123", bcrypt.gensalt())
    query(
        "INSERT INTO users (id, email, password_hash, role) VALUES (:id, 'admin@example.com', :pw, 'Admin')",
        id=admin_id,
        pw=pw_hash
    )
    
    # Login as Admin
    resp = client.post("/auth", params={"email": "admin@example.com", "password": "admin123"})
    assert resp.status_code == 200
    admin_token = resp.json()["token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    
    # 2. Create Feature
    resp = client.post(
        "/feature", 
        params={"name": "button_color", "value": "blue", "type": "string"},
        headers=admin_headers
    )
    assert resp.status_code == 200

    # 3. Create Experiment
    experiment_payload = {
        "variants": [
            {"value": "red", "fraction": 0.5},
            {"value": "green", "fraction": 0.5}
        ]
    }
    resp = client.post(
        "/experiment", 
        params={"feature_name": "button_color", "name": "color_test", "fraction": 1.0},
        json=experiment_payload["variants"], # Wait, the API signature expects variants in Body
        headers=admin_headers
    )
    # Debugging API signature: 
    # def add_experiment(feature_name: str, name: str, fraction: float = 1.0, variants: list[dict] = Body([]), ...)
    # So we pass params for query and json for body.
    assert resp.status_code == 200
    exp_id = resp.json()["id"]

    # 4. Transition Experiment to REVIEW -> APPROVED -> LAUNCHED
    # Since we are Admin, we can approve our own experiment (score 2 for Admin)
    resp = client.put(f"/experiment/{exp_id}/state", params={"state": "REVIEW"}, headers=admin_headers)
    assert resp.status_code == 200
    
    resp = client.put(f"/experiment/{exp_id}/state", params={"state": "APPROVED"}, headers=admin_headers)
    assert resp.status_code == 200
    
    resp = client.put(f"/experiment/{exp_id}/state", params={"state": "LAUNCHED"}, headers=admin_headers)
    assert resp.status_code == 200

    # 5. User Decision
    # Create a new user (the subject)
    user_id = "test-user-1" 
    # We need a token for this user to call /feature? 
    # The `get_feature_value` endpoint uses `Depends(get_current_user)`.
    # So the client app needs to authenticate?
    # In the README/one-pager, it says "personId = u42".
    # But the API requires a Bearer token. 
    # So the client app must authenticate first? 
    # Or maybe the system is designed for server-to-server where the server uses a service token?
    # The current implementation checks `user["uid"]`. 
    # So yes, we need to register a user.
    
    resp = client.post("/auth", params={"email": "user@example.com", "password": "user123"})
    user_token = resp.json()["token"]
    user_uid = resp.json()["id"]
    user_headers = {"Authorization": f"Bearer {user_token}"}
    
    # Get feature
    resp = client.get("/feature", params={"name": "button_color"}, headers=user_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["value"] in ["red", "green"]
    assert "decision_id" in data
    
    # 6. Send Event
    decision_id = data["decision_id"]
    event_payload = [
        {
            "what": "EXPOSURE",
            "decision_id": decision_id,
            "where": "home_screen"
        }
    ]
    resp = client.post("/events", json=event_payload, headers=user_headers)
    assert resp.status_code == 200
    assert resp.json()["processed"] == 1

    # 7. Check Report
    resp = client.get(f"/report/{exp_id}", headers=user_headers)
    assert resp.status_code == 200
    report = resp.json()
    assert len(report["variants"]) == 2
    # One variant should have users=1
    total_users = sum(v["users"] for v in report["variants"])
    assert total_users == 1
