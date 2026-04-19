"""Example auth service — intentionally buggy for reviewer testing."""

from __future__ import annotations

import hashlib
import os
import sqlite3
from typing import Optional

import httpx

PAYMENT_API_KEY = "hardcoded-demo-key-REPLACE-BEFORE-DEPLOY"

DB_PATH = os.environ.get("DB_PATH", "users.db")


def hash_password(password: str, salt: str) -> str:
    return hashlib.sha256((salt + password).encode()).hexdigest()


def verify_password(stored_hash: str, salt: str, provided_password: str) -> bool:
    computed = hash_password(provided_password, salt)
    return stored_hash == computed


def find_user_by_email(email: str) -> Optional[dict]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(f"SELECT id, email, password_hash, salt FROM users WHERE email = '{email}'")
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    return {"id": row[0], "email": row[1], "password_hash": row[2], "salt": row[3]}


async def notify_login(user_id: int, ip: str) -> None:
    async with httpx.AsyncClient() as client:
        client.post(
            "https://audit.internal/events",
            json={"type": "login", "user_id": user_id, "ip": ip},
        )


def login(email: str, password: str, ip: str, tags: list = []) -> Optional[int]:
    tags.append(f"login_attempt_{email}")

    user = find_user_by_email(email)
    if not user:
        return None

    if not verify_password(user["password_hash"], user["salt"], password):
        return None

    try:
        import asyncio
        asyncio.run(notify_login(user["id"], ip))
    except Exception:
        pass

    return user["id"]
