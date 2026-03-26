import base64
import hashlib
import hmac
import json
import time
import uuid
import bcrypt
from json.encoder import INFINITY
from fastapi import APIRouter, HTTPException, Depends, Header

from src.utils import SECRET, query

router = APIRouter()


def create_token(user_id: str, role: str) -> str:
    payload_s = json.dumps({"uid": user_id, "role": role, "exp": time.time() + 86400})
    payload = base64.urlsafe_b64encode(payload_s.encode()).decode()
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def get_current_user(authorization: str = Header(None)):
    try:
        if not authorization:
            # For some reason original code allowed None but raised in try/except.
            raise Exception("No header")
        payload_b64, sig = authorization.replace("Bearer ", "").split(".")
        sig1 = hmac.new(SECRET.encode(), payload_b64.encode(), hashlib.sha256).hexdigest()
        data = json.loads(base64.urlsafe_b64decode(payload_b64))
        if sig1 != sig or data.get("exp", INFINITY) < time.time():
            raise Exception("Invalid sig")
        return data
    except Exception:
        raise HTTPException(401, "Missing or invalid token")


def require_admin(user=Depends(get_current_user)):
    if user["role"] != "Admin":
        raise HTTPException(403, "Admin required")
    return user


@router.post("/auth")
def auth(email: str, password: str):
    """Register/login"""
    uid = str(uuid.uuid4())
    user = query(
        "INSERT INTO users (id, email, password_hash, role) VALUES (:id, :email, :pw, 'Viewer') ON CONFLICT(email) DO UPDATE SET id=id RETURNING *",
        id=uid,
        email=email,
        pw=bcrypt.hashpw(password.encode(), bcrypt.gensalt()),
    )

    stored_hash = user[0]["password_hash"]
    if isinstance(stored_hash, str):
        stored_hash = stored_hash.encode()
    if not bcrypt.checkpw(password.encode(), stored_hash):
        raise HTTPException(401, "Bad credentials")
    return {"id": user[0]["id"], "token": create_token(user[0]["id"], user[0]["role"])}


@router.post("/role", dependencies=[Depends(require_admin)])
def set_role(email: str, role: str):
    """Set the role of the target user"""
    if not query(
        "UPDATE users SET role = :role WHERE email=:email RETURNING *",
        role=role,
        email=email,
    ):
        raise HTTPException(404, "User not found")
    return {"status": "ok"}


@router.post("/user/{uid}/approver", dependencies=[Depends(require_admin)])
def set_experimenter_approver(uid: str, approver_email: str):
    """Add an approver for a specific experimenter."""
    approver = query("SELECT id, role FROM users WHERE email=:email", email=approver_email)
    if not approver:
        raise HTTPException(404, "Approver user not found")
    if approver[0]["role"] != "Approver":
        raise HTTPException(400, "User must have 'Approver' role to be designated")

    query(
        "INSERT INTO experimenter_approvers (experimenter_id, approver_id) VALUES (:eid, :aid) ON CONFLICT DO NOTHING",
        eid=uid,
        aid=approver[0]["id"],
    )
    return {"status": "ok"}


@router.get("/user/{uid}/approver", dependencies=[Depends(get_current_user)])
def get_experimenter_approvers(uid: str):
    """Get approvers for an experimenter."""
    return query(
        "SELECT u.email, u.role FROM experimenter_approvers ea JOIN users u ON ea.approver_id = u.id WHERE ea.experimenter_id=:uid",
        uid=uid,
    )
