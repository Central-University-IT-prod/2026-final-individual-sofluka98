import hashlib
import hmac
import time

from fastapi import APIRouter, Body, Depends, HTTPException
from src.utils import (
    SECRET,
    MAX_EXPERIMENTS_PER_USER,
    query,
)
from src.users import get_current_user

router = APIRouter()


def create_decision_id(exp_id, var_id, user_id):
    """This is necessary to later connect views with selected decisions that affected them"""
    payload = f"{exp_id}:{var_id}:{user_id}:{int(time.time())}"
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def assign_user_to_experiment(user_id: str, feature_name: str) -> dict | None:
    # Check max experiments
    count = query(
        """SELECT count(*) as c
        FROM user_experiments ue
        JOIN experiments e ON ue.experiment_id = e.id
        WHERE ue.user_id=:u AND e.state='LAUNCHED' AND ue.status='ENABLED'""",
        u=user_id,
    )[0]["c"]
    if count >= MAX_EXPERIMENTS_PER_USER:
        return None

    recent_activity = query(
        "SELECT 1 FROM user_experiments WHERE user_id=:u AND assigned_at > datetime('now', '-7 days')",
        u=user_id,
    )
    if recent_activity:
        return None

    # Get active experiment for feature (only one allowed per feature)
    rows = query(
        """
        SELECT e.id as experiment_id, e.fraction, e.targeting, v.id as variant_id, v.value, v.fraction as v_fraction
        FROM experiments e
        JOIN experiment_variant v ON v.experiment_id = e.id
        WHERE e.feature_name=:f AND e.state='LAUNCHED'
          AND e.id = (SELECT id FROM experiments WHERE feature_name=:f AND state='LAUNCHED' LIMIT 1)
        """,
        f=feature_name,
    )
    if not rows:
        return None

    exp_id = rows[0]["experiment_id"]
    exp_frac = rows[0]["fraction"]
    targeting = rows[0]["targeting"]

    q = f"SELECT 1 FROM users WHERE id=:u AND ({targeting})"
    if not query(q, read_only=True, u=user_id):
        return None

    # Hash for experiment inclusion
    def getfrac(s):
        hash = int(hashlib.sha1(s.encode()).hexdigest(), 16)
        return (hash % 10000) / 10000.0

    if getfrac(f"{user_id}{exp_id}") >= exp_frac:
        return None

    frac = getfrac(f"{user_id}{exp_id}variant")

    for row in rows:
        frac -= row["v_fraction"]
        if frac < 0:
            query(
                "INSERT INTO user_experiments (user_id, experiment_id, variant_id, status) VALUES (:u, :e, :v, 'ENABLED') ON CONFLICT DO NOTHING",
                u=user_id,
                e=exp_id,
                v=row["variant_id"],
            )
            return dict(row)
    return None


def evaluate_feature(name: str, user_id: str):
    feature = query("SELECT * FROM features WHERE name = :name", name=name)
    if not feature:
        raise HTTPException(404, "Feature not found")

    existing = query(
        """
        SELECT v.value, e.id as experiment_id, v.id as variant_id
        FROM user_experiments ue
        JOIN experiments e ON ue.experiment_id = e.id
        JOIN experiment_variant v ON ue.variant_id = v.id
        WHERE ue.user_id=:user_id AND e.feature_name=:feature AND e.state='LAUNCHED' AND ue.status='ENABLED'
    """,
        user_id=user_id,
        feature=name,
    )
    if existing:
        res = dict(existing[0])
        res["decision_id"] = create_decision_id(res["experiment_id"], res["variant_id"], user_id)
        return res

    assigned = assign_user_to_experiment(user_id, name)
    if assigned:
        assigned["decision_id"] = create_decision_id(assigned["experiment_id"], assigned["variant_id"], user_id)
        return assigned

    res = dict(feature[0])
    res["value"] = res["default_value"]
    res["decision_id"] = create_decision_id(None, None, user_id)
    return res


@router.post("/features")
def decide(request: dict = Body(...), user=Depends(get_current_user)):
    """Batch decision endpoint."""
    flags = request.get("flags", [])
    results = {}
    for flag in flags:
        try:
            results[flag] = evaluate_feature(flag, user["uid"])
        except HTTPException as e:
            results[flag] = {"error": str(e.detail)}
    return results


@router.get("/feature")
def get_feature_value(name: str, user=Depends(get_current_user)):
    """Get feature value for the current user."""
    return evaluate_feature(name, user["uid"])


@router.post("/feature")
def set_feature(
    features: list[dict] = Body(None),
    name: str | None = None,
    value: str | None = None,
    type: str = "string",
    user=Depends(get_current_user),
):
    """Create features with the default value. Supports batch (body) or single (query params)."""
    if user["role"] not in ["Admin", "Experimenter"]:
        raise HTTPException(403, "Experimenter or Admin required")

    if features:
        for f in features:
            query(
                "INSERT OR REPLACE INTO features (name, default_value, type) VALUES (:name, :val, :type)",
                name=f["name"],
                val=f["value"],
                type=f.get("type", "string"),
            )
    elif name is not None and value is not None:
        query(
            "INSERT OR REPLACE INTO features (name, default_value, type) VALUES (:name, :val, :type)",
            name=name,
            val=value,
            type=type,
        )
    else:
        raise HTTPException(400, "Provide features list or name/value params")

    return {"status": "ok"}
