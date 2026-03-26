import pytest
from .test_b3_lifecycle import setup_user

def test_health_ready_metrics(client):
    admin_id, admin_headers = setup_user(client, role="Admin", email="admin_health@test.com")
    
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    
    resp = client.get("/metrics", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "system" in data
    assert "http_requests" in data["system"]
    assert "http_5xx_errors" in data["system"]
