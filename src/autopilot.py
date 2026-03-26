import json
import uuid

from fastapi import APIRouter, Body, Depends, HTTPException
from src.utils import query, log_history, notify
from src.users import get_current_user

router = APIRouter()


def notify_owner(eid: str, message: str):
    """Notify experiment owner via all verified channels."""
    owner = query(
        "SELECT u.email FROM experiments e JOIN users u ON e.owner=u.id WHERE e.id=:id",
        id=eid,
    )
    if owner:
        notify(message, owner[0]["email"])


def ramp_advance(exp_id: str):
    """Advance experiment to the next ramp step if observation window elapsed."""
    plan = query("SELECT * FROM ramp_plans WHERE experiment_id=:eid AND active=1", eid=exp_id)
    if not plan:
        return
    plan = plan[0]
    steps = json.loads(plan["steps"])

    # Check observation window
    elapsed = query(
        "SELECT (julianday('now') - julianday(:ts)) * 1440 as mins",
        ts=plan["last_step_at"],
    )
    if elapsed and elapsed[0]["mins"] < plan["observation_minutes"]:
        return

    current_step = plan["current_step"]
    if current_step + 1 < len(steps):
        next_step = current_step + 1
        new_fraction = steps[next_step]
        query("UPDATE experiments SET fraction=:f WHERE id=:id", f=new_fraction, id=exp_id)
        query(
            "UPDATE ramp_plans SET current_step=:s, last_step_at=CURRENT_TIMESTAMP WHERE id=:id",
            s=next_step,
            id=plan["id"],
        )
        log_history(
            "AUTOPILOT_ADVANCE",
            {
                "experiment_id": exp_id,
                "step": next_step,
                "fraction": new_fraction,
            },
        )
        notify_owner(
            exp_id,
            f"Autopilot: step {next_step}/{len(steps) - 1}, fraction={new_fraction}",
        )
    else:
        # Already at last step
        query("UPDATE ramp_plans SET active=0 WHERE id=:id", id=plan["id"])
        log_history("AUTOPILOT_COMPLETE", {"experiment_id": exp_id})
        notify_owner(exp_id, "Autopilot: ramp-up complete (100%)")


def ramp_safety(exp_id: str):
    """Execute safety action for the experiment's ramp plan."""
    plan = query("SELECT * FROM ramp_plans WHERE experiment_id=:eid AND active=1", eid=exp_id)
    if not plan:
        return
    plan = plan[0]
    steps = json.loads(plan["steps"])
    action = plan["safety_action"]

    if action == "ROLLBACK_STEP" and plan["current_step"] > 0:
        prev = plan["current_step"] - 1
        query("UPDATE experiments SET fraction=:f WHERE id=:id", f=steps[prev], id=exp_id)
        query(
            "UPDATE ramp_plans SET current_step=:s, last_step_at=CURRENT_TIMESTAMP WHERE id=:id",
            s=prev,
            id=plan["id"],
        )
    else:
        # PAUSE, STOP, or ROLLBACK_STEP at step 0
        query("UPDATE experiments SET state='PAUSED' WHERE id=:id", id=exp_id)
        query("UPDATE ramp_plans SET active=0 WHERE id=:id", id=plan["id"])

    log_history(
        "AUTOPILOT_SAFETY",
        {"experiment_id": exp_id, "action": action, "step": plan["current_step"]},
    )
    notify_owner(exp_id, f"Autopilot safety triggered: {action}")


# --- Endpoints ---


@router.post("/autopilot")
def create_ramp_plan(
    experiment_id: str,
    steps: list[float] = Body(...),
    gate_condition: str = Body(...),
    safety_condition: str | None = Body(None),
    safety_action: str = Body("PAUSE"),
    observation_minutes: int = Body(60),
    user=Depends(get_current_user),
):
    """Create a ramp plan for an experiment. Generates gate/safety rules."""
    exp = query("SELECT state, owner FROM experiments WHERE id=:id", id=experiment_id)
    if not exp:
        raise HTTPException(404, "Experiment not found")
    if exp[0]["state"] != "LAUNCHED":
        raise HTTPException(400, "Experiment must be LAUNCHED")
    if user["role"] != "Admin" and user["uid"] != exp[0]["owner"]:
        raise HTTPException(403, "Admin or Owner required")

    # Check no existing plan
    if query("SELECT 1 FROM ramp_plans WHERE experiment_id=:eid", eid=experiment_id):
        raise HTTPException(400, "Ramp plan already exists for this experiment")

    plan_id = str(uuid.uuid4())
    query(
        "INSERT INTO ramp_plans (id, experiment_id, steps, safety_action, observation_minutes) "
        "VALUES (:id, :eid, :steps, :sa, :om)",
        id=plan_id,
        eid=experiment_id,
        steps=json.dumps(steps),
        sa=safety_action,
        om=observation_minutes,
    )

    # Set initial fraction
    query("UPDATE experiments SET fraction=:f WHERE id=:id", f=steps[0], id=experiment_id)

    # Create gate rule
    gate_rule_id = str(uuid.uuid4())
    query(
        "INSERT INTO rules (id, condition, action, parameters) VALUES (:id, :cond, :act, :params)",
        id=gate_rule_id,
        cond=gate_condition,
        act=f"RAMP_ADVANCE {experiment_id}",
        params=json.dumps({"eid": experiment_id}),
    )

    # Create safety rule if provided
    safety_rule_id = None
    if safety_condition:
        safety_rule_id = str(uuid.uuid4())
        query(
            "INSERT INTO rules (id, condition, action, parameters) VALUES (:id, :cond, :act, :params)",
            id=safety_rule_id,
            cond=safety_condition,
            act=f"RAMP_SAFETY {experiment_id}",
            params=json.dumps({"eid": experiment_id}),
        )

    log_history(
        "AUTOPILOT_CREATED",
        {"experiment_id": experiment_id, "steps": steps, "plan_id": plan_id},
    )

    return {
        "plan_id": plan_id,
        "gate_rule_id": gate_rule_id,
        "safety_rule_id": safety_rule_id,
    }


@router.get("/autopilot/{experiment_id}", dependencies=[Depends(get_current_user)])
def get_ramp_plan(experiment_id: str):
    """Get ramp plan status."""
    plan = query("SELECT * FROM ramp_plans WHERE experiment_id=:eid", eid=experiment_id)
    if not plan:
        raise HTTPException(404, "No ramp plan for this experiment")
    p = dict(plan[0])
    p["steps"] = json.loads(p["steps"])
    p["total_steps"] = len(p["steps"])
    return p


@router.put("/autopilot/{experiment_id}")
def update_ramp_plan(
    experiment_id: str,
    active: int | None = Body(None),
    override_step: int | None = Body(None),
    user=Depends(get_current_user),
):
    """Pause/resume autopilot or override step."""
    plan = query("SELECT * FROM ramp_plans WHERE experiment_id=:eid", eid=experiment_id)
    if not plan:
        raise HTTPException(404, "No ramp plan for this experiment")

    exp = query("SELECT owner FROM experiments WHERE id=:id", id=experiment_id)
    if user["role"] != "Admin" and user["uid"] != exp[0]["owner"]:
        raise HTTPException(403, "Admin or Owner required")

    plan = plan[0]
    steps = json.loads(plan["steps"])

    if active is not None:
        query(
            "UPDATE ramp_plans SET active=:a WHERE experiment_id=:eid",
            a=active,
            eid=experiment_id,
        )
        log_history(
            "AUTOPILOT_TOGGLE",
            {"experiment_id": experiment_id, "active": active, "user": user["uid"]},
        )

    if override_step is not None:
        if override_step < 0 or override_step >= len(steps):
            raise HTTPException(400, f"Step must be 0-{len(steps) - 1}")
        query(
            "UPDATE ramp_plans SET current_step=:s, last_step_at=CURRENT_TIMESTAMP WHERE experiment_id=:eid",
            s=override_step,
            eid=experiment_id,
        )
        query(
            "UPDATE experiments SET fraction=:f WHERE id=:id",
            f=steps[override_step],
            id=experiment_id,
        )
        log_history(
            "AUTOPILOT_OVERRIDE",
            {
                "experiment_id": experiment_id,
                "step": override_step,
                "fraction": steps[override_step],
                "user": user["uid"],
            },
        )

    return {"status": "ok"}


@router.delete("/autopilot/{experiment_id}")
def delete_ramp_plan(experiment_id: str, user=Depends(get_current_user)):
    """Remove ramp plan and its generated rules."""
    plan = query("SELECT * FROM ramp_plans WHERE experiment_id=:eid", eid=experiment_id)
    if not plan:
        raise HTTPException(404, "No ramp plan for this experiment")

    exp = query("SELECT owner FROM experiments WHERE id=:id", id=experiment_id)
    if user["role"] != "Admin" and user["uid"] != exp[0]["owner"]:
        raise HTTPException(403, "Admin or Owner required")

    # Delete generated rules
    query(
        "DELETE FROM rules WHERE action IN (:a1, :a2)",
        a1=f"RAMP_ADVANCE {experiment_id}",
        a2=f"RAMP_SAFETY {experiment_id}",
    )
    query("DELETE FROM ramp_plans WHERE experiment_id=:eid", eid=experiment_id)

    log_history("AUTOPILOT_DELETED", {"experiment_id": experiment_id})
    return {"status": "ok"}
