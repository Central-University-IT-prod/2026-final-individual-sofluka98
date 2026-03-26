"""Comprehensive tests covering new endpoints and edge cases for higher coverage."""

import bcrypt
from unittest.mock import patch

from src.utils import query
from .test_b3_lifecycle import setup_user


def launch_experiment(client, h, feature, name, variants=None):
    """Helper: create feature + experiment, launch it, return experiment id."""
    if variants is None:
        variants = [{"value": "A", "fraction": 0.5}, {"value": "B", "fraction": 0.5}]
    client.post("/feature", params={"name": feature, "value": "default"}, headers=h)
    resp = client.post(
        "/experiment",
        params={"feature_name": feature, "name": name, "fraction": 1.0},
        json=variants,
        headers=h,
    )
    eid = resp.json()["id"]
    client.put(f"/experiment/{eid}/state", params={"state": "REVIEW"}, headers=h)
    client.put(f"/experiment/{eid}/state", params={"state": "APPROVED"}, headers=h)
    client.put(f"/experiment/{eid}/state", params={"state": "LAUNCHED"}, headers=h)
    return eid


# ======================== Experiments ========================


def test_list_experiments(client):
    _, h = setup_user(client, role="Admin", email="list@t.com")
    assert client.get("/experiments", headers=h).json() == []

    client.post("/feature", params={"name": "f_l", "value": "v"}, headers=h)
    client.post("/experiment", params={"feature_name": "f_l", "name": "e1"}, json=[], headers=h)
    data = client.get("/experiments", headers=h).json()
    assert len(data) == 1
    assert data[0]["owner_email"] == "list@t.com"


def test_list_experiments_no_auth(client):
    assert client.get("/experiments").status_code == 401


def test_update_experiment(client):
    _, h = setup_user(client, role="Admin", email="upd@t.com")
    client.post("/feature", params={"name": "f_u", "value": "v"}, headers=h)
    eid = client.post(
        "/experiment", params={"feature_name": "f_u", "name": "eu"}, json=[{"value": "A", "fraction": 1.0}], headers=h
    ).json()["id"]

    client.put(f"/experiment/{eid}", json={"name": "new", "fraction": 0.5, "targeting": "1=1"}, headers=h)
    exp = client.get(f"/experiment/{eid}", headers=h).json()
    assert exp["name"] == "new"
    assert exp["fraction"] == 0.5
    assert exp["version"] == 2


def test_update_experiment_variants(client):
    _, h = setup_user(client, role="Admin", email="updv@t.com")
    client.post("/feature", params={"name": "f_uv", "value": "v"}, headers=h)
    eid = client.post(
        "/experiment", params={"feature_name": "f_uv", "name": "euv"}, json=[{"value": "X", "fraction": 1.0}], headers=h
    ).json()["id"]

    client.put(
        f"/experiment/{eid}",
        json={"variants": [{"value": "Y", "fraction": 0.5}, {"value": "Z", "fraction": 0.5}]},
        headers=h,
    )
    assert len(client.get(f"/experiment/{eid}", headers=h).json()["variants"]) == 2


def test_update_reverts_review(client):
    _, h = setup_user(client, role="Admin", email="rev@t.com")
    client.post("/feature", params={"name": "f_r", "value": "v"}, headers=h)
    eid = client.post(
        "/experiment", params={"feature_name": "f_r", "name": "er"}, json=[{"value": "A", "fraction": 1.0}], headers=h
    ).json()["id"]
    client.put(f"/experiment/{eid}/state", params={"state": "REVIEW"}, headers=h)
    assert client.get(f"/experiment/{eid}", headers=h).json()["state"] == "REVIEW"

    client.put(f"/experiment/{eid}", json={"name": "changed"}, headers=h)
    assert client.get(f"/experiment/{eid}", headers=h).json()["state"] == "DRAFT"


def test_add_variant(client):
    _, h = setup_user(client, role="Admin", email="av@t.com")
    client.post("/feature", params={"name": "f_av", "value": "v"}, headers=h)
    eid = client.post(
        "/experiment", params={"feature_name": "f_av", "name": "eav"}, json=[], headers=h
    ).json()["id"]
    assert client.post(f"/experiment/{eid}/variant", params={"value": "Z", "fraction": 1.0}, headers=h).status_code == 200


def test_add_variant_reverts_review(client):
    _, h = setup_user(client, role="Admin", email="avr@t.com")
    client.post("/feature", params={"name": "f_avr", "value": "v"}, headers=h)
    eid = client.post(
        "/experiment", params={"feature_name": "f_avr", "name": "eavr"}, json=[{"value": "A", "fraction": 1.0}], headers=h
    ).json()["id"]
    client.put(f"/experiment/{eid}/state", params={"state": "REVIEW"}, headers=h)
    client.post(f"/experiment/{eid}/variant", params={"value": "Z", "fraction": 0.5}, headers=h)
    assert client.get(f"/experiment/{eid}", headers=h).json()["state"] == "DRAFT"


def test_cannot_modify_launched(client):
    _, h = setup_user(client, role="Admin", email="cml@t.com")
    eid = launch_experiment(client, h, "f_cml", "ecml")
    assert client.put(f"/experiment/{eid}", json={"name": "x"}, headers=h).status_code == 400
    assert client.post(f"/experiment/{eid}/variant", params={"value": "Z", "fraction": 1.0}, headers=h).status_code == 400


def test_invalid_state_transition(client):
    _, h = setup_user(client, role="Admin", email="ist@t.com")
    client.post("/feature", params={"name": "f_ist", "value": "v"}, headers=h)
    eid = client.post(
        "/experiment", params={"feature_name": "f_ist", "name": "eist"}, json=[], headers=h
    ).json()["id"]
    assert client.put(f"/experiment/{eid}/state", params={"state": "LAUNCHED"}, headers=h).status_code == 400


def test_experiment_not_found(client):
    _, h = setup_user(client, role="Admin", email="enf@t.com")
    assert client.get("/experiment/nonexistent", headers=h).status_code == 404
    assert client.put("/experiment/nonexistent/state", params={"state": "REVIEW"}, headers=h).status_code == 404


# ======================== Features ========================


def test_feature_not_found(client):
    _, h = setup_user(client, role="Viewer", email="fnf@t.com")
    assert client.get("/feature", params={"name": "nope"}, headers=h).status_code == 404


def test_feature_default_no_experiment(client):
    _, h = setup_user(client, role="Admin", email="fde@t.com")
    client.post("/feature", params={"name": "f_d", "value": "def"}, headers=h)
    _, vh = setup_user(client, role="Viewer", email="fde_v@t.com")
    assert client.get("/feature", params={"name": "f_d"}, headers=vh).json()["value"] == "def"


def test_batch_decide(client):
    _, h = setup_user(client, role="Admin", email="bd@t.com")
    client.post("/feature", params={"name": "f_bd", "value": "v"}, headers=h)
    _, vh = setup_user(client, role="Viewer", email="bd_v@t.com")
    data = client.post("/features", json={"flags": ["f_bd", "missing"]}, headers=vh).json()
    assert "f_bd" in data
    assert "error" in data["missing"]


def test_batch_feature_create(client):
    _, h = setup_user(client, role="Admin", email="bfc@t.com")
    resp = client.post("/feature", json=[{"name": "fa", "value": "1"}, {"name": "fb", "value": "2"}], headers=h)
    assert resp.status_code == 200


def test_feature_create_no_body(client):
    _, h = setup_user(client, role="Admin", email="fnb@t.com")
    resp = client.post("/feature", headers=h)
    assert resp.status_code in (400, 422)


def test_feature_viewer_cannot_create(client):
    _, h = setup_user(client, role="Viewer", email="fvc@t.com")
    assert client.post("/feature", params={"name": "x", "value": "y"}, headers=h).status_code == 403


# ======================== Report Enhancements ========================


def test_report_data_quality(client):
    _, h = setup_user(client, role="Admin", email="dq@t.com")
    eid = launch_experiment(client, h, "f_dq", "edq")

    _, vh = setup_user(client, role="Viewer", email="dq_v@t.com")
    resp = client.get("/feature", params={"name": "f_dq"}, headers=vh)
    did = resp.json().get("decision_id")
    client.post("/events", json=[{"what": "EXPOSURE", "where": "app", "decision_id": did}], headers=vh)

    report = client.get(f"/report/{eid}", headers=h).json()
    assert "data_quality" in report
    dq = report["data_quality"]
    assert dq["total_events"] >= 1
    assert "attribution_rate" in dq
    assert "traffic_skew" in dq
    assert len(dq["traffic_skew"]) >= 1


def test_report_segmentation(client):
    _, h = setup_user(client, role="Admin", email="seg@t.com")
    eid = launch_experiment(client, h, "f_seg", "eseg")

    _, vh = setup_user(client, role="Viewer", email="seg_v@t.com")
    resp = client.get("/feature", params={"name": "f_seg"}, headers=vh)
    did = resp.json().get("decision_id")
    client.post(
        "/events",
        json=[{"what": "EXPOSURE", "where": "app", "decision_id": did, "parameters": {"platform": "iOS"}}],
        headers=vh,
    )

    report = client.get(f"/report/{eid}", params={"segment_by": "platform"}, headers=h).json()
    assert "available_segments" in report
    assert "iOS" in report["available_segments"]

    # With segment_value filter
    report2 = client.get(
        f"/report/{eid}", params={"segment_by": "platform", "segment_value": "iOS"}, headers=h
    ).json()
    assert report2["data_quality"]["total_events"] >= 1


def test_report_invalid_segment(client):
    _, h = setup_user(client, role="Admin", email="iseg@t.com")
    eid = launch_experiment(client, h, "f_iseg", "eiseg")
    assert client.get(f"/report/{eid}", params={"segment_by": "DROP TABLE"}, headers=h).status_code == 400


def test_report_csv(client):
    _, h = setup_user(client, role="Admin", email="csv@t.com")
    eid = launch_experiment(client, h, "f_csv", "ecsv")
    client.post("/metric", params={"eid": eid, "description": "COUNT(*)"}, headers=h)

    resp = client.get(f"/report/{eid}/csv", headers=h)
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert "variant_id" in resp.text


def test_report_not_found(client):
    _, h = setup_user(client, role="Admin", email="rnf@t.com")
    assert client.get("/report/nonexistent", headers=h).status_code == 404


# ======================== Users ========================


def test_auth_wrong_password(client):
    pw = bcrypt.hashpw(b"correct", bcrypt.gensalt())
    query("INSERT INTO users (id, email, password_hash, role) VALUES ('u1', 'wp@t.com', :pw, 'Viewer')", pw=pw)
    assert client.post("/auth", params={"email": "wp@t.com", "password": "wrong"}).status_code == 401


def test_set_role(client):
    _, h = setup_user(client, role="Admin", email="sr@t.com")
    setup_user(client, role="Viewer", email="target@t.com")
    assert client.post("/role", params={"email": "target@t.com", "role": "Experimenter"}, headers=h).status_code == 200


def test_set_role_not_found(client):
    _, h = setup_user(client, role="Admin", email="srnf@t.com")
    assert client.post("/role", params={"email": "nobody@t.com", "role": "Admin"}, headers=h).status_code == 404


def test_approver_management(client):
    _, h = setup_user(client, role="Admin", email="am@t.com")
    exp_id, _ = setup_user(client, role="Experimenter", email="exp_am@t.com")
    _, _ = setup_user(client, role="Approver", email="app_am@t.com")

    resp = client.post(f"/user/{exp_id}/approver", params={"approver_email": "app_am@t.com"}, headers=h)
    assert resp.status_code == 200

    resp = client.get(f"/user/{exp_id}/approver", headers=h)
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_approver_not_found(client):
    _, h = setup_user(client, role="Admin", email="anf@t.com")
    assert client.post("/user/u1/approver", params={"approver_email": "nobody@t.com"}, headers=h).status_code == 404


def test_approver_wrong_role(client):
    _, h = setup_user(client, role="Admin", email="awr@t.com")
    setup_user(client, role="Viewer", email="viewer_awr@t.com")
    assert client.post("/user/u1/approver", params={"approver_email": "viewer_awr@t.com"}, headers=h).status_code == 400


# ======================== SQL Endpoint ========================


def test_sql_endpoint(client):
    """SQL endpoint uses multiprocessing.Pool which can't share the test DB engine.
    We mock timeout_query to call query() directly."""
    from unittest.mock import patch
    from src.utils import query as real_query

    _, h = setup_user(client, role="Admin", email="sql@t.com")
    with patch("src.main.timeout_query", side_effect=lambda q, **kw: real_query(q, **kw)):
        resp = client.get("/sql", params={"filter_sql": "SELECT 1 as v"}, headers=h)
    assert resp.status_code == 200


def test_sql_invalid(client):
    _, h = setup_user(client, role="Admin", email="sqli@t.com")
    assert client.get("/sql", params={"filter_sql": "INVALID !!!"}, headers=h).status_code == 400


def test_sql_requires_admin(client):
    _, h = setup_user(client, role="Viewer", email="sqlv@t.com")
    assert client.get("/sql", params={"filter_sql": "SELECT 1"}, headers=h).status_code == 403


# ======================== Guardrails (cooldown, template) ========================


def test_rule_with_cooldown(client):
    _, h = setup_user(client, role="Admin", email="cd@t.com")
    resp = client.post(
        "/rule",
        params={"condition": "SELECT 0", "action": "NOTIFY x@t.com", "cooldown_minutes": "60"},
        headers=h,
    )
    assert resp.status_code == 200


def test_rule_with_template(client):
    _, h = setup_user(client, role="Admin", email="tpl@t.com")
    resp = client.post(
        "/rule",
        params={
            "condition": "SELECT 0",
            "action": "NOTIFY x@t.com",
            "template": "Alert: {experiment_id} val={value}",
        },
        headers=h,
    )
    assert resp.status_code == 200


def test_rule_duplicate(client):
    _, h = setup_user(client, role="Admin", email="dup@t.com")
    params = {"condition": "SELECT 1", "action": "STOP_EXPERIMENT x"}
    client.post("/rule", params=params, headers=h)
    assert client.post("/rule", params=params, headers=h).status_code == 400


# ======================== Autopilot ========================


def test_autopilot_crud(client):
    _, h = setup_user(client, role="Admin", email="ap@t.com")
    eid = launch_experiment(client, h, "f_ap", "eap")

    # Create
    resp = client.post(
        "/autopilot",
        params={"experiment_id": eid},
        json={
            "steps": [0.1, 0.5, 1.0],
            "gate_condition": "SELECT 1",
            "observation_minutes": 30,
        },
        headers=h,
    )
    assert resp.status_code == 200
    assert "plan_id" in resp.json()

    # Get
    resp = client.get(f"/autopilot/{eid}", headers=h)
    assert resp.status_code == 200
    p = resp.json()
    assert p["active"] == 1
    assert p["current_step"] == 0
    assert p["total_steps"] == 3

    # Pause
    resp = client.put(f"/autopilot/{eid}", json={"active": 0}, headers=h)
    assert resp.status_code == 200
    assert client.get(f"/autopilot/{eid}", headers=h).json()["active"] == 0

    # Resume
    client.put(f"/autopilot/{eid}", json={"active": 1}, headers=h)

    # Override step
    resp = client.put(f"/autopilot/{eid}", json={"override_step": 2}, headers=h)
    assert resp.status_code == 200
    assert client.get(f"/autopilot/{eid}", headers=h).json()["current_step"] == 2

    # Invalid override
    assert client.put(f"/autopilot/{eid}", json={"override_step": 99}, headers=h).status_code == 400

    # Delete
    assert client.delete(f"/autopilot/{eid}", headers=h).status_code == 200
    assert client.get(f"/autopilot/{eid}", headers=h).status_code == 404


def test_autopilot_not_found(client):
    _, h = setup_user(client, role="Admin", email="apnf@t.com")
    assert client.get("/autopilot/nonexistent", headers=h).status_code == 404


def test_autopilot_not_launched(client):
    _, h = setup_user(client, role="Admin", email="apnl@t.com")
    client.post("/feature", params={"name": "f_apnl", "value": "v"}, headers=h)
    eid = client.post(
        "/experiment", params={"feature_name": "f_apnl", "name": "eapnl"}, json=[], headers=h
    ).json()["id"]
    resp = client.post(
        "/autopilot",
        params={"experiment_id": eid},
        json={"steps": [0.5, 1.0], "gate_condition": "SELECT 1"},
        headers=h,
    )
    assert resp.status_code == 400


def test_autopilot_duplicate(client):
    _, h = setup_user(client, role="Admin", email="apdup@t.com")
    eid = launch_experiment(client, h, "f_apd", "eapd")
    body = {"steps": [0.5, 1.0], "gate_condition": "SELECT 1"}
    client.post("/autopilot", params={"experiment_id": eid}, json=body, headers=h)
    assert client.post("/autopilot", params={"experiment_id": eid}, json=body, headers=h).status_code == 400


def test_autopilot_with_safety(client):
    _, h = setup_user(client, role="Admin", email="aps@t.com")
    eid = launch_experiment(client, h, "f_aps", "eaps")
    resp = client.post(
        "/autopilot",
        params={"experiment_id": eid},
        json={
            "steps": [0.1, 1.0],
            "gate_condition": "SELECT 1",
            "safety_condition": "SELECT 0",
            "safety_action": "ROLLBACK_STEP",
        },
        headers=h,
    )
    assert resp.status_code == 200
    assert resp.json()["safety_rule_id"] is not None


# ======================== Notify endpoints ========================


def test_notify_subscribe_email(client):
    _, h = setup_user(client, role="Admin", email="nse@t.com")
    resp = client.post("/notify/subscribe", params={"channel": "email"}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["verified"] is True


def test_notify_subscribe_telegram(client):
    _, h = setup_user(client, role="Admin", email="nst@t.com")
    resp = client.post("/notify/subscribe", params={"channel": "telegram"}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["verified"] is False


def test_notify_subscribe_invalid(client):
    _, h = setup_user(client, role="Admin", email="nsi@t.com")
    assert client.post("/notify/subscribe", params={"channel": "sms"}, headers=h).status_code == 400


def test_notify_channels(client):
    _, h = setup_user(client, role="Admin", email="nc@t.com")
    client.post("/notify/subscribe", params={"channel": "email"}, headers=h)
    resp = client.get("/notify/channels", headers=h)
    assert resp.status_code == 200
    assert len(resp.json()) >= 1


def test_notify_unsubscribe(client):
    _, h = setup_user(client, role="Admin", email="nu@t.com")
    client.post("/notify/subscribe", params={"channel": "email"}, headers=h)
    assert client.delete("/notify/unsubscribe", params={"channel": "email"}, headers=h).status_code == 200
    assert len(client.get("/notify/channels", headers=h).json()) == 0


def test_notify_verify_invalid(client):
    assert client.post("/notify/verify", params={"email": "x@t.com", "code": "000000"}).status_code == 400


# ======================== Utils: notify function ========================


def test_notify_function(client):
    """Test that notify() resolves subscriptions and attempts to send."""
    _, h = setup_user(client, role="Admin", email="nf@t.com")
    client.post("/notify/subscribe", params={"channel": "email"}, headers=h)

    with patch("src.notify.send_email") as mock_email:
        from src.utils import notify
        notify("test message", "nf@t.com")
        mock_email.assert_called_once()


# ======================== Health/Ready ========================


def test_ready_endpoint(client):
    assert client.get("/ready").status_code == 200
    assert client.get("/ready").json()["status"] == "ok"


# ======================== check_rules() execution ========================


def test_check_rules_stop_experiment(client):
    """check_rules() with STOP_EXPERIMENT action."""
    _, h = setup_user(client, role="Admin", email="cr_stop@t.com")
    eid = launch_experiment(client, h, "f_crs", "ecrs")

    # Create a rule that fires
    client.post("/rule", params={"condition": "SELECT 1", "action": f"STOP_EXPERIMENT {eid}"}, headers=h)

    # Fire check_rules via sending events
    _, vh = setup_user(client, role="Viewer", email="cr_stop_v@t.com")
    client.get("/feature", params={"name": "f_crs"}, headers=vh)
    client.post("/events", json=[{"what": "EXPOSURE", "where": "x"}], headers=vh)

    exp = client.get(f"/experiment/{eid}", headers=h).json()
    assert exp["state"] == "PAUSED"


def test_check_rules_increase_rollout(client):
    """check_rules() with INCREASE_ROLLOUT action."""
    _, h = setup_user(client, role="Admin", email="cr_inc@t.com")
    eid = launch_experiment(client, h, "f_cri", "ecri")

    # Set fraction low
    query("UPDATE experiments SET fraction=0.1 WHERE id=:id", id=eid)

    client.post("/rule", params={"condition": "SELECT 1", "action": f"INCREASE_ROLLOUT {eid}"}, headers=h)

    _, vh = setup_user(client, role="Viewer", email="cr_inc_v@t.com")
    client.get("/feature", params={"name": "f_cri"}, headers=vh)
    client.post("/events", json=[{"what": "EXPOSURE", "where": "x"}], headers=vh)

    exp = query("SELECT fraction FROM experiments WHERE id=:id", id=eid)
    assert exp[0]["fraction"] == 0.2  # 0.1 + 0.1


def test_check_rules_notify(client):
    """check_rules() with NOTIFY action and cooldown."""
    _, h = setup_user(client, role="Admin", email="cr_notify@t.com")
    client.post("/notify/subscribe", params={"channel": "email"}, headers=h)

    client.post(
        "/rule",
        params={
            "condition": "SELECT 1",
            "action": "NOTIFY cr_notify@t.com",
            "cooldown_minutes": "60",
            "template": "Alert: {value}",
        },
        headers=h,
    )

    _, vh = setup_user(client, role="Viewer", email="cr_notify_v@t.com")
    with patch("src.notify.send_email"):
        client.post("/events", json=[{"what": "EXPOSURE", "where": "x"}], headers=vh)

    # Verify last_notified_at was set
    rule = query("SELECT last_notified_at FROM rules WHERE action='NOTIFY cr_notify@t.com'")
    assert rule[0]["last_notified_at"] is not None


def test_check_rules_notify_owner(client):
    """check_rules() with NOTIFY_OWNER action."""
    _, h = setup_user(client, role="Admin", email="cr_no@t.com")
    eid = launch_experiment(client, h, "f_crno", "ecrno")
    client.post("/notify/subscribe", params={"channel": "email"}, headers=h)

    client.post("/rule", params={"condition": "SELECT 1", "action": f"NOTIFY_OWNER {eid}"}, headers=h)

    _, vh = setup_user(client, role="Viewer", email="cr_no_v@t.com")
    client.get("/feature", params={"name": "f_crno"}, headers=vh)
    with patch("src.notify.send_email"):
        client.post("/events", json=[{"what": "EXPOSURE", "where": "x"}], headers=vh)


# ======================== Autopilot ramp_advance / ramp_safety ========================


def test_ramp_advance_executes(client):
    """ramp_advance via check_rules RAMP_ADVANCE action."""
    _, h = setup_user(client, role="Admin", email="ra@t.com")
    eid = launch_experiment(client, h, "f_ra", "era")
    client.post("/notify/subscribe", params={"channel": "email"}, headers=h)

    resp = client.post(
        "/autopilot",
        params={"experiment_id": eid},
        json={"steps": [0.1, 0.5, 1.0], "gate_condition": "SELECT 1", "observation_minutes": 0},
        headers=h,
    )
    assert resp.status_code == 200

    # Set last_step_at to the past so observation window passes
    query("UPDATE ramp_plans SET last_step_at=datetime('now', '-1 hour') WHERE experiment_id=:eid", eid=eid)

    _, vh = setup_user(client, role="Viewer", email="ra_v@t.com")
    client.get("/feature", params={"name": "f_ra"}, headers=vh)
    with patch("src.notify.send_email"):
        client.post("/events", json=[{"what": "EXPOSURE", "where": "x"}], headers=vh)

    plan = client.get(f"/autopilot/{eid}", headers=h).json()
    assert plan["current_step"] >= 1


def test_ramp_safety_executes(client):
    """ramp_safety via check_rules RAMP_SAFETY action."""
    _, h = setup_user(client, role="Admin", email="rs@t.com")
    eid = launch_experiment(client, h, "f_rs", "ers")
    client.post("/notify/subscribe", params={"channel": "email"}, headers=h)

    client.post(
        "/autopilot",
        params={"experiment_id": eid},
        json={
            "steps": [0.1, 0.5, 1.0],
            "gate_condition": "SELECT 0",
            "safety_condition": "SELECT 1",
            "safety_action": "PAUSE",
            "observation_minutes": 0,
        },
        headers=h,
    )

    _, vh = setup_user(client, role="Viewer", email="rs_v@t.com")
    client.get("/feature", params={"name": "f_rs"}, headers=vh)
    with patch("src.notify.send_email"):
        client.post("/events", json=[{"what": "EXPOSURE", "where": "x"}], headers=vh)

    exp = client.get(f"/experiment/{eid}", headers=h).json()
    assert exp["state"] == "PAUSED"


def test_ramp_safety_rollback_step(client):
    """ramp_safety with ROLLBACK_STEP action."""
    _, h = setup_user(client, role="Admin", email="rsb@t.com")
    eid = launch_experiment(client, h, "f_rsb", "ersb")
    client.post("/notify/subscribe", params={"channel": "email"}, headers=h)

    client.post(
        "/autopilot",
        params={"experiment_id": eid},
        json={
            "steps": [0.1, 0.5, 1.0],
            "gate_condition": "SELECT 0",
            "safety_condition": "SELECT 1",
            "safety_action": "ROLLBACK_STEP",
            "observation_minutes": 0,
        },
        headers=h,
    )

    # Advance to step 1 manually
    client.put(f"/autopilot/{eid}", json={"override_step": 1}, headers=h)

    _, vh = setup_user(client, role="Viewer", email="rsb_v@t.com")
    client.get("/feature", params={"name": "f_rsb"}, headers=vh)
    with patch("src.notify.send_email"):
        client.post("/events", json=[{"what": "EXPOSURE", "where": "x"}], headers=vh)

    plan = client.get(f"/autopilot/{eid}", headers=h).json()
    assert plan["current_step"] == 0


# ======================== Experiment decision ========================


def test_fix_decision(client):
    """POST /experiment/{id}/decision endpoint."""
    _, h = setup_user(client, role="Admin", email="fd@t.com")
    eid = launch_experiment(client, h, "f_fd", "efd")

    resp = client.post(
        f"/experiment/{eid}/decision",
        json={"outcome": "rollout", "justification": "Good results"},
        headers=h,
    )
    assert resp.status_code == 200
    exp = client.get(f"/experiment/{eid}", headers=h).json()
    assert exp["state"] == "COMPLETED"
    assert exp["outcome"] == "rollout"


def test_fix_decision_not_owner(client):
    _, h = setup_user(client, role="Admin", email="fdo@t.com")
    eid = launch_experiment(client, h, "f_fdo", "efdo")

    _, vh = setup_user(client, role="Viewer", email="fdo_v@t.com")
    resp = client.post(
        f"/experiment/{eid}/decision",
        json={"outcome": "ROLLBACK", "justification": "Bad"},
        headers=vh,
    )
    assert resp.status_code == 403


# ======================== Experimenter create experiment ========================


def test_experimenter_creates_experiment(client):
    _, h = setup_user(client, role="Admin", email="ec_a@t.com")
    client.post("/feature", params={"name": "f_ec", "value": "v"}, headers=h)

    _, eh = setup_user(client, role="Experimenter", email="ec_e@t.com")
    resp = client.post(
        "/experiment",
        params={"feature_name": "f_ec", "name": "test_exp"},
        json=[{"value": "A", "fraction": 1.0}],
        headers=eh,
    )
    assert resp.status_code == 200


def test_viewer_cannot_create_experiment(client):
    _, h = setup_user(client, role="Admin", email="vc_a@t.com")
    client.post("/feature", params={"name": "f_vc", "value": "v"}, headers=h)

    _, vh = setup_user(client, role="Viewer", email="vc_v@t.com")
    resp = client.post(
        "/experiment",
        params={"feature_name": "f_vc", "name": "test_exp"},
        json=[],
        headers=vh,
    )
    assert resp.status_code == 403


def test_experiment_feature_not_found(client):
    _, h = setup_user(client, role="Admin", email="efnf@t.com")
    resp = client.post(
        "/experiment",
        params={"feature_name": "nonexistent", "name": "x"},
        json=[],
        headers=h,
    )
    assert resp.status_code == 404


# ======================== Events edge cases ========================


def test_events_missing_what(client):
    _, h = setup_user(client, role="Viewer", email="emw@t.com")
    resp = client.post("/events", json=[{"where": "test"}], headers=h)
    assert resp.status_code == 200
    assert len(resp.json()["errors"]) == 1


def test_events_unknown_type(client):
    _, h = setup_user(client, role="Viewer", email="eut@t.com")
    resp = client.post("/events", json=[{"what": "NONEXISTENT_TYPE", "where": "x"}], headers=h)
    assert resp.status_code == 200
    assert len(resp.json()["errors"]) == 1


# ======================== Metrics endpoint ========================


def test_get_metrics(client):
    _, h = setup_user(client, role="Admin", email="gm@t.com")
    resp = client.get("/metrics", headers=h)
    assert resp.status_code == 200
    data = resp.json()
    assert "system" in data
    assert "business" in data
    assert "active_experiments" in data["system"]


# ======================== Approval flow ========================


def test_partial_approval(client):
    """Approver with score=1 should not approve, Admin with score=2 should."""
    _, admin_h = setup_user(client, role="Admin", email="pa_a@t.com")
    exp_id, exp_h = setup_user(client, role="Experimenter", email="pa_e@t.com")
    app_id, app_h = setup_user(client, role="Approver", email="pa_app@t.com")

    # Link approver to experimenter
    client.post(f"/user/{exp_id}/approver", params={"approver_email": "pa_app@t.com"}, headers=admin_h)

    # Create feature and experiment
    client.post("/feature", params={"name": "f_pa", "value": "v"}, headers=admin_h)
    eid = client.post(
        "/experiment",
        params={"feature_name": "f_pa", "name": "epa"},
        json=[{"value": "A", "fraction": 1.0}],
        headers=exp_h,
    ).json()["id"]

    # Submit for review
    client.put(f"/experiment/{eid}/state", params={"state": "REVIEW"}, headers=exp_h)

    # Approver approves (score=1, not enough)
    resp = client.put(f"/experiment/{eid}/state", params={"state": "APPROVED"}, headers=app_h)
    assert resp.status_code == 200
    assert "1/2" in resp.json()["message"]

    # Should still be in REVIEW
    assert client.get(f"/experiment/{eid}", headers=exp_h).json()["state"] == "REVIEW"

    # Admin approves (score=2+, should approve)
    client.put(f"/experiment/{eid}/state", params={"state": "APPROVED"}, headers=admin_h)
    assert client.get(f"/experiment/{eid}", headers=exp_h).json()["state"] == "APPROVED"


# ======================== Notify: send functions with mocks ========================


def test_send_email_mocked(client):
    """Test send_email function with mocked subprocess."""
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = type("R", (), {"returncode": 0, "stderr": ""})()
        from src.notify import send_email

        send_email("test@t.com", "Subj", "Body")
        mock_run.assert_called_once()


def test_send_telegram_mocked(client):
    """Test send_telegram function with mocked httpx."""
    with patch("httpx.post") as mock_post:
        mock_post.return_value = type("R", (), {"status_code": 200, "raise_for_status": lambda self: None})()
        from src.notify import send_telegram

        send_telegram("123", "hello")
        mock_post.assert_called_once()


# ======================== Review permission ========================


def test_review_only_owner_or_admin(client):
    _, admin_h = setup_user(client, role="Admin", email="rp_a@t.com")
    _, exp_h = setup_user(client, role="Experimenter", email="rp_e@t.com")
    _, viewer_h = setup_user(client, role="Viewer", email="rp_v@t.com")

    client.post("/feature", params={"name": "f_rp", "value": "v"}, headers=admin_h)
    eid = client.post(
        "/experiment",
        params={"feature_name": "f_rp", "name": "erp"},
        json=[],
        headers=exp_h,
    ).json()["id"]

    # Viewer cannot submit for review
    resp = client.put(f"/experiment/{eid}/state", params={"state": "REVIEW"}, headers=viewer_h)
    assert resp.status_code == 403


# ======================== Active experiment conflict ========================


def test_active_experiment_conflict(client):
    """Cannot launch second experiment for same feature if one is active."""
    _, h = setup_user(client, role="Admin", email="aec@t.com")
    client.post("/feature", params={"name": "f_aec", "value": "v"}, headers=h)

    eid1 = launch_experiment(client, h, "f_aec", "e1")

    eid2 = client.post(
        "/experiment",
        params={"feature_name": "f_aec", "name": "e2"},
        json=[{"value": "X", "fraction": 1.0}],
        headers=h,
    ).json()["id"]

    client.put(f"/experiment/{eid2}/state", params={"state": "REVIEW"}, headers=h)
    client.put(f"/experiment/{eid2}/state", params={"state": "APPROVED"}, headers=h)
    resp = client.put(f"/experiment/{eid2}/state", params={"state": "LAUNCHED"}, headers=h)
    assert resp.status_code == 400
    assert "already active" in resp.json()["detail"]


# ======================== Metrics refresh ========================


def test_refresh_metrics(client):
    """refresh_metrics_for_active_experiments runs without error."""
    from src.metrics import refresh_metrics_for_active_experiments

    _, h = setup_user(client, role="Admin", email="rm@t.com")
    eid = launch_experiment(client, h, "f_rm", "erm")
    client.post("/metric", params={"eid": eid, "description": "COUNT(*)"}, headers=h)

    # Should not raise
    refresh_metrics_for_active_experiments()


def test_add_metric_experiment_not_found(client):
    _, h = setup_user(client, role="Admin", email="amnf@t.com")
    resp = client.post("/metric", params={"eid": "nonexistent", "description": "COUNT(*)"}, headers=h)
    assert resp.status_code == 404
