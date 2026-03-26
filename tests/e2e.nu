#!/usr/bin/env nu
# E2E smoke test — run after `docker compose up -d`
# Usage: nu tests/e2e.nu

let url = "http://localhost:80"

def check [label: string, ok: bool] {
  if $ok {
    print $"  ✓ ($label)"
  } else {
    print $"  ✗ ($label) FAILED"
    exit 1
  }
}

print "=== LOTTY A/B Platform E2E Smoke Test ==="
print ""

# 1. Health & Ready
print "1. Health & Readiness"
let health = (http get $"($url)/health")
check "GET /health" ($health.status == "ok")

let ready = (http get $"($url)/ready")
check "GET /ready" ($ready.status == "ok")

# 2. Auth — login as admin
print "2. Authentication"
let admin = (http post $"($url)/auth?email=lotty@example.com&password=admin123" "")
check "POST /auth (admin login)" ($admin.token | is-not-empty)
let token = $admin.token
let headers = [Authorization $"Bearer ($token)"]

# Login as viewer
let viewer = (http post $"($url)/auth?email=viewer@example.com&password=view123" "")
check "POST /auth (viewer login)" ($viewer.token | is-not-empty)
let v_token = $viewer.token
let v_headers = [Authorization $"Bearer ($v_token)"]

# 3. Experiments list
print "3. Experiments"
let exps = (http get $"($url)/experiments" -H $headers)
check "GET /experiments" (($exps | length) >= 4)
check "Has launched experiment" (($exps | where state == "LAUNCHED" | length) >= 1)

# 4. Get experiment detail
print "4. Experiment Detail"
let exp_id = "exp-btn-001"
let exp = (http get $"($url)/experiment/($exp_id)" -H $headers)
check "GET /experiment/{id}" ($exp.name == "Button Color: Blue vs Red")
check "Has variants" (($exp.variants | length) == 2)
check "Has metrics" (($exp.metrics | length) >= 1)

# 5. Feature flag evaluation
print "5. Feature Flag Evaluation"
let feat = (http get $"($url)/feature?name=button_color" -H $v_headers)
check "GET /feature" ($feat.value | is-not-empty)
check "Has decision_id" ($feat.decision_id | is-not-empty)

# 6. Batch decide
print "6. Batch Decide"
let batch = (http post $"($url)/features" -H $v_headers -t "application/json" ({flags: ["button_color", "checkout_layout", "nonexistent"]} | to json))
check "POST /features" ($batch.button_color | is-not-empty)
check "Unknown flag returns error" ($batch.nonexistent.error | is-not-empty)

# 7. Events
print "7. Events"
let ev_resp = (http post $"($url)/events" -H $v_headers -t "application/json" ([{what: "EXPOSURE", where: "test", decision_id: "test:123"}] | to json))
check "POST /events" ($ev_resp.status == "ok")

# 8. Report
print "8. Report"
let report = (http get $"($url)/report/($exp_id)" -H $headers)
check "GET /report/{id}" ($report.experiment_id == $exp_id)
check "Report has variants" (($report.variants | length) == 2)
check "Report has data_quality" ($report.data_quality | is-not-empty)

# 9. Report CSV
print "9. CSV Export"
let csv_resp = (http get $"($url)/report/($exp_id)/csv" -H $headers --raw)
check "GET /report/{id}/csv" ($csv_resp | str contains "variant_id")

# 10. Segmentation
print "10. Segmentation"
let seg_report = (http get $"($url)/report/($exp_id)?segment_by=platform" -H $headers)
check "Segment by platform" ($seg_report.available_segments | is-not-empty)

# 11. Metrics endpoint
print "11. System Metrics"
let metrics = (http get $"($url)/metrics" -H $headers)
check "GET /metrics" ($metrics.system | is-not-empty)
check "Has active_experiments count" ($metrics.system.active_experiments >= 1)

# 12. Guardrail rules
print "12. Guardrails"
let rule = (http post $"($url)/rule?condition=SELECT+0&action=NOTIFY+test@test.com" -H $headers "")
check "POST /rule" ($rule.id | is-not-empty)

# 13. Notification subscribe
print "13. Notifications"
let sub = (http post $"($url)/notify/subscribe?channel=email" -H $headers "")
check "POST /notify/subscribe" ($sub.verified == true)

let channels = (http get $"($url)/notify/channels" -H $headers)
check "GET /notify/channels" (($channels | length) >= 1)

# 14. User management
print "14. User Management"
let set_role = (http post $"($url)/role?email=viewer@example.com&role=Viewer" -H $headers "")
check "POST /role" ($set_role.status == "ok")

# 15. Autopilot
print "15. Autopilot"
let ap = (http post $"($url)/autopilot?experiment_id=($exp_id)" -H $headers -t "application/json" ({steps: [0.1, 0.5, 1.0], gate_condition: "SELECT 1", observation_minutes: 30} | to json))
check "POST /autopilot" ($ap.plan_id | is-not-empty)

let ap_get = (http get $"($url)/autopilot/($exp_id)" -H $headers)
check "GET /autopilot/{id}" ($ap_get.total_steps == 3)

print ""
print "=== All E2E checks passed ==="
