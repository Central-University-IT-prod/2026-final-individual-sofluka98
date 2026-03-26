import uuid

from fastapi import APIRouter, Body, Depends, HTTPException
from src.utils import query, log_history
from src.users import get_current_user, require_admin

router = APIRouter()


@router.get("/experiments", dependencies=[Depends(get_current_user)])
def list_experiments():
    """List all experiments with owner email."""
    rows = query(
        "SELECT e.*, u.email as owner_email FROM experiments e LEFT JOIN users u ON e.owner = u.id ORDER BY e.rowid DESC"
    )
    return [dict(r) for r in rows]


@router.post("/experiment")
def add_experiment(
    feature_name: str,
    name: str,
    fraction: float = 1.0,
    variants: list[dict] = Body([]),
    user=Depends(get_current_user),
):
    """Create a new experiment for a feature."""
    if user["role"] not in ["Admin", "Experimenter"]:
        raise HTTPException(403, "Experimenter or Admin required")

    if not query("SELECT name FROM features WHERE name=:n", n=feature_name):
        raise HTTPException(404, "Feature not found")
    eid = str(uuid.uuid4())
    query(
        "INSERT INTO experiments (id, feature_name, name, fraction, owner) VALUES (:id, :fid, :name, :frac, :owner) ON CONFLICT DO NOTHING",
        id=eid,
        fid=feature_name,
        name=name,
        frac=fraction,
        owner=user["uid"],
    )

    for v in variants:
        query(
            "INSERT INTO experiment_variant (id, experiment_id, value, fraction) VALUES (:id, :eid, :val, :frac)",
            id=str(uuid.uuid4()),
            eid=eid,
            val=v["value"],
            frac=v["fraction"],
        )

    log_history(
        "CREATE_EXPERIMENT",
        {
            "id": eid,
            "name": name,
            "feature": feature_name,
            "fraction": fraction,
            "owner": user["uid"],
            "variants": variants,
        },
    )
    return {"id": eid}


@router.post("/experiment/{id}/variant", dependencies=[Depends(require_admin)])
def add_variant(id: str, value: str, fraction: float):
    """Add a variant to an experiment."""
    exp = query("SELECT state FROM experiments WHERE id=:id", id=id)
    if not exp:
        raise HTTPException(404, "Experiment not found")
    if exp[0]["state"] not in ["DRAFT", "REVIEW"]:
        raise HTTPException(400, "Cannot modify active or completed experiment")

    query(
        "INSERT INTO experiment_variant (id, experiment_id, value, fraction) VALUES (:id, :eid, :val, :frac)",
        id=str(uuid.uuid4()),
        eid=id,
        val=value,
        frac=fraction,
    )

    # If in REVIEW, revert to DRAFT and clear approvals
    if exp[0]["state"] == "REVIEW":
        query("UPDATE experiments SET state='DRAFT' WHERE id=:id", id=id)
        query("DELETE FROM approves WHERE experiment=:id", id=id)

    return {"status": "ok"}


@router.put("/experiment/{id}")
def update_experiment(
    id: str,
    name: str = Body(None),
    fraction: float = Body(None),
    targeting: str = Body(None),
    variants: list[dict] = Body(None),
    user=Depends(require_admin),
):
    """Update experiment properties. Allowed only if not active."""
    exp = query("SELECT state FROM experiments WHERE id=:id", id=id)
    if not exp:
        raise HTTPException(404, "Experiment not found")
    if exp[0]["state"] in ["LAUNCHED", "PAUSED", "COMPLETED", "ARCHIVE"]:
        raise HTTPException(400, "Cannot modify active or completed experiment")

    if exp[0]["state"] in ["REVIEW", "APPROVED"]:
        query("UPDATE experiments SET state='DRAFT' WHERE id=:id", id=id)
        query("DELETE FROM approves WHERE experiment=:id", id=id)

    updated = False
    if name is not None:
        query("UPDATE experiments SET name=:name WHERE id=:id", name=name, id=id)
        updated = True
    if fraction is not None:
        query("UPDATE experiments SET fraction=:frac WHERE id=:id", frac=fraction, id=id)
        updated = True
    if targeting is not None:
        query("UPDATE experiments SET targeting=:t WHERE id=:id", t=targeting, id=id)
        updated = True
    if variants is not None:
        query("DELETE FROM experiment_variant WHERE experiment_id=:id", id=id)
        for v in variants:
            query(
                "INSERT INTO experiment_variant (id, experiment_id, value, fraction) VALUES (:id, :eid, :val, :frac)",
                id=str(uuid.uuid4()),
                eid=id,
                val=v["value"],
                frac=v["fraction"],
            )
        updated = True

    if updated:
        query("UPDATE experiments SET version=version+1 WHERE id=:id", id=id)

    log_history(
        "UPDATE_EXPERIMENT",
        {
            "id": id,
            "updates": {
                "name": name,
                "fraction": fraction,
                "targeting": targeting,
                "variants": variants,
            },
            "user": user["uid"],
        },
    )
    return {"status": "ok"}


@router.put("/experiment/{id}/state")
def set_experiment_state(id: str, state: str, user=Depends(get_current_user)):
    """Set the state of an experiment (e.g., LAUNCHED, PAUSED, APPROVED). Rollout it or rollback"""
    q = "SELECT feature_name, state, owner FROM experiments WHERE id=:id"
    exp = query(q, id=id)
    if not exp:
        raise HTTPException(404, "Experiment not found")

    owner_id = exp[0]["owner"]
    feature_name = exp[0]["feature_name"]
    current_state = exp[0]["state"]

    # Validate transition
    valid_transitions = {
        "DRAFT": ["REVIEW"],
        "REVIEW": ["APPROVED", "DRAFT", "REJECTED"],
        "APPROVED": ["LAUNCHED"],
        "LAUNCHED": ["PAUSED", "COMPLETED"],
        "PAUSED": ["LAUNCHED", "COMPLETED"],
        "COMPLETED": ["ARCHIVE"],
        "REJECTED": ["DRAFT"],
        "ARCHIVE": [],
    }

    if state not in valid_transitions.get(current_state, []):
        raise HTTPException(400, f"Invalid state transition from {current_state} to {state}")

    # Permission checks
    if state == "APPROVED":
        is_designated = query(
            "SELECT 1 FROM experimenter_approvers WHERE experimenter_id=:eid AND approver_id=:aid",
            eid=owner_id,
            aid=user["uid"],
        )

        if user["role"] != "Admin" and not (user["role"] == "Approver" and owner_id and is_designated):
            raise HTTPException(403, "Admin or designated Approver required")

        q = "INSERT INTO approves (id, approver, experiment) VALUES (:id, :u, :e) ON CONFLICT DO NOTHING"
        query(q, id=str(uuid.uuid4()), u=user["uid"], e=id)

        score = query(
            """
            SELECT SUM(CASE WHEN u.role = 'Admin' THEN 2 ELSE 1 END) as score
            FROM approves a
            JOIN users u ON a.approver = u.id
            LEFT JOIN experiments e ON a.experiment = e.id
            LEFT JOIN experimenter_approvers ea ON e.owner = ea.experimenter_id AND a.approver = ea.approver_id
            WHERE a.experiment = :id AND (u.role = 'Admin' OR (u.role = 'Approver' AND ea.approver_id IS NOT NULL))
        """,
            id=id,
        )

        current_score = score[0]["score"] if score and score[0]["score"] else 0

        if current_score < 2:
            return {
                "status": "ok",
                "message": f"Approval recorded. Current score: {current_score}/2",
            }

    elif state in ["LAUNCHED", "PAUSED", "COMPLETED", "ARCHIVE"]:
        if user["role"] != "Admin" and user["uid"] != owner_id:
            raise HTTPException(403, "Admin or Owner required")

    elif state == "REVIEW":
        if user["uid"] != owner_id and user["role"] != "Admin":
            raise HTTPException(403, "Only owner or admin can submit for review")

    if state in ["LAUNCHED", "PAUSED"]:
        # Safety check: ensure we still have enough approvals before launching
        # This protects against approvals being revoked or state being manipulated
        if state == "LAUNCHED":
            score = query(
                """
                SELECT SUM(CASE WHEN u.role = 'Admin' THEN 2 ELSE 1 END) as score
                FROM approves a
                JOIN users u ON a.approver = u.id
                LEFT JOIN experiments e ON a.experiment = e.id
                LEFT JOIN experimenter_approvers ea ON e.owner = ea.experimenter_id AND a.approver = ea.approver_id
                WHERE a.experiment = :id AND (u.role = 'Admin' OR (u.role = 'Approver' AND ea.approver_id IS NOT NULL))
            """,
                id=id,
            )
            current_score = score[0]["score"] if score and score[0]["score"] else 0
            if current_score < 2:
                raise HTTPException(400, f"Insufficient approvals to launch. Score: {current_score}/2")

        q = "SELECT id FROM experiments WHERE feature_name=:f AND state IN ('LAUNCHED', 'PAUSED') AND id != :id"
        active = query(q, f=feature_name, id=id)
        if active:
            msg = f"Another experiment ({active[0]['id']}) is already active for this feature"
            raise HTTPException(400, msg)

    query("UPDATE experiments SET state=:s WHERE id=:id", s=state, id=id)

    rec = {"id": id, "state": state, "user": user["uid"]}
    log_history("UPDATE_EXPERIMENT_STATE", rec)
    return {"status": "ok"}


@router.get("/experiment/{id}", dependencies=[Depends(get_current_user)])
def get_experiment(id: str):
    """Get experiment details including variants."""
    exp = query("SELECT * FROM experiments WHERE id=:id", id=id)
    if not exp:
        raise HTTPException(404, "Experiment not found")

    res = dict(exp[0])
    res["variants"] = query("SELECT * FROM experiment_variant WHERE experiment_id=:id", id=id)
    res["metrics"] = query("SELECT * FROM metrics WHERE experiment_id=:id", id=id)
    return res


@router.post("/experiment/{id}/decision")
def fix_decision(
    id: str,
    outcome: str = Body(...),
    justification: str = Body(...),
    user=Depends(get_current_user),
):
    """Fix the outcome of the experiment."""
    q = "SELECT state, owner FROM experiments WHERE id=:id"
    exp = query(q, id=id)
    if not exp:
        raise HTTPException(404, "Experiment not found")

    if user["role"] != "Admin" and user["uid"] != exp[0]["owner"]:
        raise HTTPException(403, "Admin or Owner required")

    query(
        "UPDATE experiments SET state='COMPLETED', outcome=:out, justification=:just WHERE id=:id",
        out=outcome,
        just=justification,
        id=id,
    )
    log_history(
        "DECISION",
        {
            "experiment_id": id,
            "outcome": outcome,
            "justification": justification,
            "user": user["uid"],
        },
    )
    return {"status": "ok"}
