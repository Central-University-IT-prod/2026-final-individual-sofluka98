import json
import uuid

from fastapi import APIRouter, Body, Depends
from src.utils import query
from src.users import get_current_user, require_admin
from src.metrics import refresh_metrics_for_active_experiments
from src.guardrails import check_rules

router = APIRouter()


@router.post("/event_type", dependencies=[Depends(require_admin)])
def add_event_type(
    name: str,
    description: str,
    required_parameters: str = "{}",
    should_be_shown: bool = True,
):
    """Register a new event type."""
    query(
        "INSERT INTO event_types (name, description, required_parameters, should_be_shown) VALUES (:n, :d, :r, :s) ON CONFLICT DO NOTHING",
        n=name,
        d=description,
        r=required_parameters,
        s=int(should_be_shown),
    )
    return {"status": "ok"}


@router.post("/events")
def add_events(events: list[dict] = Body(...), user=Depends(get_current_user)):
    """Record a batch of user events. Format: [{"what": "...", "where": "...", "decision_id": "...", "ts": "...", "parameters": {...}}]"""
    user_id = user["uid"]
    processed = 0
    errors = []

    # Cache event types (simple caching for now)
    et_rows = query("SELECT name, required_parameters FROM event_types")
    event_types = {row["name"]: json.loads(row["required_parameters"]) for row in et_rows}

    for idx, evt in enumerate(events):
        what = evt.get("what")
        where = evt.get("where")
        decision_id = evt.get("decision_id")
        ts = evt.get("ts")
        params = evt.get("parameters", {})

        # Validation
        if not what:
            errors.append({"index": idx, "error": "Missing 'what'"})
            continue

        if what not in event_types:
            errors.append({"index": idx, "error": f"Unknown event type: {what}"})
            continue

        # Validate required parameters
        req_params = event_types[what]
        missing_params = [p for p in req_params if p not in params]
        if missing_params:
            errors.append(
                {
                    "index": idx,
                    "error": f"Missing required parameters: {missing_params}",
                }
            )
            continue

        eid = str(uuid.uuid4())
        try:
            # Store parameters as JSON string
            params_json = json.dumps(params)

            if ts:
                result = query(
                    "INSERT INTO events (id, user_id, what, where_url, decision_id, ts, parameters) VALUES (:id, :user_id, :what, :where, :did, :ts, :params) ON CONFLICT DO NOTHING RETURNING id",
                    id=eid,
                    user_id=user_id,
                    what=what,
                    where=where,
                    did=decision_id,
                    ts=ts,
                    params=params_json,
                )
            else:
                result = query(
                    "INSERT INTO events (id, user_id, what, where_url, decision_id, parameters) VALUES (:id, :user_id, :what, :where, :did, :params) ON CONFLICT DO NOTHING RETURNING id",
                    id=eid,
                    user_id=user_id,
                    what=what,
                    where=where,
                    did=decision_id,
                    params=params_json,
                )
            if result:
                processed += 1
        except Exception as e:
            errors.append({"index": idx, "error": str(e)})
            continue

    # Update metrics and check rules
    refresh_metrics_for_active_experiments()
    check_rules()

    return {"status": "ok", "processed": processed, "errors": errors}
