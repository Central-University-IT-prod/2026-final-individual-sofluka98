import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from src.utils import query, log_history
from src.users import require_admin

router = APIRouter()


def _format_message(rule, value):
    """Build notification message from template or default format."""
    tpl = rule.get("template")
    parts = rule["action"].split(" ")
    exp_id = parts[1] if len(parts) >= 2 else ""
    if tpl:
        return tpl.format(experiment_id=exp_id, value=value, condition=rule["condition"])
    prefix = " ".join(parts[2:]) + " " if len(parts) > 2 else ""
    return f"{prefix}Rule triggered: {rule['condition']} (value: {value})"


def _cooldown_ok(rule):
    """Return True if the rule is not in cooldown."""
    cd = rule.get("cooldown_minutes") or 0
    if cd <= 0 or not rule.get("last_notified_at"):
        return True
    elapsed = query(
        "SELECT (julianday('now') - julianday(:ts)) * 1440 AS mins",
        read_only=True,
        ts=rule["last_notified_at"],
    )
    return elapsed and elapsed[0]["mins"] >= cd


def _mark_notified(rule_id):
    query("UPDATE rules SET last_notified_at = CURRENT_TIMESTAMP WHERE id=:id", id=rule_id)


def check_rules():
    # Batch: collect messages per recipient, send once at the end
    batch: dict[str, list[str]] = {}

    for rule in query("SELECT * FROM rules"):
        try:
            rule_params = {}
            if rule.get("parameters"):
                try:
                    rule_params = json.loads(rule["parameters"])
                except (json.JSONDecodeError, TypeError):
                    pass

            res = query(rule["condition"], read_only=True, **rule_params)
            if res and list(res[0].values())[0]:
                parts = rule["action"].split(" ")
                if len(parts) >= 2:
                    act, exp_id = parts[0], parts[1]
                    value = list(res[0].values())[0]

                    if act == "STOP_EXPERIMENT":
                        query("UPDATE experiments SET state='PAUSED' WHERE id=:id", id=exp_id)
                    elif act == "INCREASE_ROLLOUT":
                        query("UPDATE experiments SET fraction = MIN(fraction + 0.1, 1.0) WHERE id=:id", id=exp_id)
                    elif act == "NOTIFY":
                        if _cooldown_ok(rule):
                            target_email = parts[1]
                            batch.setdefault(target_email, []).append(_format_message(rule, value))
                            _mark_notified(rule["id"])
                    elif act == "NOTIFY_OWNER":
                        if _cooldown_ok(rule):
                            owner = query(
                                "SELECT u.email FROM experiments e JOIN users u ON e.owner = u.id WHERE e.id=:id",
                                id=exp_id,
                            )
                            if owner:
                                batch.setdefault(owner[0]["email"], []).append(_format_message(rule, value))
                                _mark_notified(rule["id"])
                    elif act == "RAMP_ADVANCE":
                        from src.autopilot import ramp_advance

                        ramp_advance(exp_id)
                    elif act == "RAMP_SAFETY":
                        from src.autopilot import ramp_safety

                        ramp_safety(exp_id)
                    log_history(
                        "GUARDRAIL_TRIGGERED",
                        {
                            "rule_id": rule["id"],
                            "condition": rule["condition"],
                            "action": rule["action"],
                            "metric_value": value,
                        },
                    )
        except Exception:
            pass

    # Send batched notifications — one message per recipient
    if batch:
        from src.utils import notify

        for recipient, messages in batch.items():
            notify("\n---\n".join(messages), recipient)


@router.post("/rule", dependencies=[Depends(require_admin)])
def add_rule(
    condition: str, action: str, parameters: str = "{}", cooldown_minutes: int = 0, template: str | None = None
):
    """Add a new rule to the system."""
    id = str(uuid.uuid4())
    try:
        query(
            "INSERT INTO rules (id, condition, action, parameters, cooldown_minutes, template) VALUES (:id, :cond, :act, :params, :cd, :tpl)",
            id=id,
            cond=condition,
            act=action,
            params=parameters,
            cd=cooldown_minutes,
            tpl=template,
        )
    except Exception:
        raise HTTPException(400, "Rule already exists")
    return {"id": id}
