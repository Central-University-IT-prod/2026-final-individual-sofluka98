import os
import random
import re
import subprocess
import time
import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException

from src.users import get_current_user
from src.utils import query, logger

router = APIRouter()

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")


# --- Low-level send functions ---


def send_email(to: str, subject: str, body: str):
    """Send email via msmtp. Config from /etc/msmtprc or ~/.msmtprc."""
    proc = subprocess.run(
        ["msmtp", to],
        input=f"Subject: {subject}\nTo: {to}\n\n{body}",
        capture_output=True,
        text=True,
        timeout=10,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"msmtp failed: {proc.stderr}")


def send_telegram(chat_id: str, text: str):
    """Send a message to a Telegram chat via Bot API."""
    resp = httpx.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=10,
    )
    resp.raise_for_status()


# --- Verification helpers ---


def generate_verification_code(email: str) -> str:
    """Generate a 6-digit code, store it, and send it via email."""
    code = str(random.randint(100000, 999999))
    expires_at = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + 900))
    query(
        "INSERT INTO verification_codes (email, code, expires_at) VALUES (:email, :code, :exp) ON CONFLICT DO NOTHING",
        email=email,
        code=code,
        exp=expires_at,
    )
    send_email(email, "LOTTY: код подтверждения", f"Ваш код подтверждения: {code}")
    return code


def verify_code(email: str, code: str) -> bool:
    """Check verification code validity. Marks as used if valid."""
    rows = query(
        "SELECT 1 FROM verification_codes WHERE email=:email AND code=:code AND used=0 AND expires_at > datetime('now')",
        email=email,
        code=code,
    )
    if not rows:
        return False
    query(
        "UPDATE verification_codes SET used=1 WHERE email=:email AND code=:code",
        email=email,
        code=code,
    )
    return True


# --- FastAPI endpoints ---


@router.post("/notify/subscribe")
def subscribe(channel: str, user=Depends(get_current_user)):
    """Subscribe current user for notifications on a channel."""
    email = query("SELECT email FROM users WHERE id=:uid", uid=user["uid"])
    if not email:
        raise HTTPException(404, "User not found")
    user_email = email[0]["email"]

    if channel == "email":
        # Auto-verify: user is already authenticated with this email
        query(
            "INSERT INTO notification_subscriptions (id, user_email, channel, target, verified) "
            "VALUES (:id, :email, 'email', :target, 1) ON CONFLICT(user_email, channel) DO UPDATE SET verified=1",
            id=str(uuid.uuid4()),
            email=user_email,
            target=user_email,
        )
        return {"status": "ok", "channel": "email", "verified": True}
    elif channel == "telegram":
        # Telegram verification happens via the bot; just create unverified placeholder
        query(
            "INSERT INTO notification_subscriptions (id, user_email, channel, target, verified) "
            "VALUES (:id, :email, 'telegram', '', 0) ON CONFLICT(user_email, channel) DO NOTHING",
            id=str(uuid.uuid4()),
            email=user_email,
        )
        return {
            "status": "ok",
            "channel": "telegram",
            "verified": False,
            "message": "Use the Telegram bot to complete verification",
        }
    else:
        raise HTTPException(400, "Unknown channel. Supported: email, telegram")


@router.post("/notify/verify")
def verify(email: str, code: str):
    """Verify an email code (used by the Telegram bot flow)."""
    if not verify_code(email, code):
        raise HTTPException(400, "Invalid or expired code")
    return {"status": "verified"}


@router.get("/notify/channels")
def get_channels(user=Depends(get_current_user)):
    """List notification subscriptions for the current user."""
    email = query("SELECT email FROM users WHERE id=:uid", uid=user["uid"])
    if not email:
        return []
    return query(
        "SELECT channel, target, verified, created_at FROM notification_subscriptions WHERE user_email=:email",
        email=email[0]["email"],
    )


@router.delete("/notify/unsubscribe")
def unsubscribe(channel: str, user=Depends(get_current_user)):
    """Remove a notification subscription."""
    email = query("SELECT email FROM users WHERE id=:uid", uid=user["uid"])
    if not email:
        raise HTTPException(404, "User not found")
    query(
        "DELETE FROM notification_subscriptions WHERE user_email=:email AND channel=:ch",
        email=email[0]["email"],
        ch=channel,
    )
    return {"status": "ok"}


# --- Telegram bot (run as separate process: python -m src.notify) ---


def run_bot():
    """Long-polling Telegram bot for email verification."""
    if not BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN not set, bot cannot start")
        return

    sessions: dict[str, dict] = {}  # chat_id -> {"state": ..., "email": ...}
    offset = 0

    logger.info("Telegram bot started")

    while True:
        try:
            resp = httpx.get(
                f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
                params={"offset": offset, "timeout": 30},
                timeout=35,
            )
            data = resp.json()
            if not data.get("ok"):
                time.sleep(5)
                continue

            for update in data.get("result", []):
                offset = update["update_id"] + 1
                msg = update.get("message")
                if not msg or not msg.get("text"):
                    continue

                chat_id = str(msg["chat"]["id"])
                text = msg["text"].strip()

                if text == "/start":
                    sessions[chat_id] = {"state": "awaiting_email"}
                    send_telegram(
                        chat_id,
                        "Отправьте email вашего аккаунта на платформе для привязки уведомлений.",
                    )
                    continue

                session = sessions.get(chat_id)
                if not session:
                    send_telegram(chat_id, "Введите /start для начала.")
                    continue

                if session["state"] == "awaiting_email":
                    email = text.lower().strip()
                    if not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
                        send_telegram(chat_id, "Неверный формат email. Попробуйте ещё раз.")
                        continue

                    user_exists = query("SELECT 1 FROM users WHERE email=:email", email=email)
                    if not user_exists:
                        send_telegram(chat_id, "Пользователь с таким email не найден.")
                        continue

                    try:
                        generate_verification_code(email)
                        session["state"] = "awaiting_code"
                        session["email"] = email
                        send_telegram(
                            chat_id,
                            f"Код подтверждения отправлен на {email}. Введите его здесь.",
                        )
                    except Exception:
                        send_telegram(chat_id, "Не удалось отправить код. Попробуйте позже.")

                elif session["state"] == "awaiting_code":
                    email = session["email"]
                    if verify_code(email, text):
                        # Upsert telegram subscription as verified
                        query(
                            "INSERT INTO notification_subscriptions (id, user_email, channel, target, verified) "
                            "VALUES (:id, :email, 'telegram', :chat_id, 1) "
                            "ON CONFLICT(user_email, channel) DO UPDATE SET target=:chat_id, verified=1",
                            id=str(uuid.uuid4()),
                            email=email,
                            chat_id=chat_id,
                        )
                        send_telegram(chat_id, "Подтверждено! Уведомления будут приходить сюда.")
                        del sessions[chat_id]
                    else:
                        send_telegram(chat_id, "Неверный или истёкший код. Попробуйте ещё раз.")

        except Exception:
            logger.warning("Telegram bot polling error, retrying...")
            time.sleep(5)


if __name__ == "__main__":
    run_bot()
