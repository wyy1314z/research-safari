from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from sqlite3 import Connection, Row

from .config import settings
from .repositories import new_id, now_iso


SESSION_COOKIE = "research_safari_session"
SESSION_DAYS = 14


def hash_secret(secret: str, *, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_secret(secret: str, stored: str) -> bool:
    try:
        algorithm, salt, digest = stored.split("$", 2)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    candidate = hash_secret(secret, salt=salt)
    return hmac.compare_digest(candidate, stored)


def ensure_default_user(conn: Connection) -> None:
    row = conn.execute("SELECT id FROM users WHERE username = ?", (settings.default_username,)).fetchone()
    if not row:
        create_user(conn, settings.default_username, settings.default_password)
    default_user = get_user_by_username(conn, settings.default_username)
    if default_user:
        conn.execute("UPDATE papers SET user_id = COALESCE(user_id, ?)", (default_user["id"],))
        conn.execute("UPDATE fusion_recipes SET user_id = COALESCE(user_id, ?)", (default_user["id"],))
        conn.execute("UPDATE llm_traces SET user_id = COALESCE(user_id, ?)", (default_user["id"],))


def create_user(conn: Connection, username: str, password: str) -> tuple[dict, str]:
    username = username.strip()
    if not username:
        raise ValueError("Username is required")
    if len(password) < 4:
        raise ValueError("Password must be at least 4 characters")
    user_id = new_id("user")
    raw_token = secrets.token_urlsafe(32)
    conn.execute(
        """
        INSERT INTO users (id, username, password_hash, api_token_hash, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, username, hash_secret(password), hash_secret(raw_token), now_iso()),
    )
    user = get_user_by_id(conn, user_id)
    if not user:
        raise ValueError("Could not create user")
    return dict(user), raw_token


def authenticate_user(conn: Connection, username: str, password: str) -> Row | None:
    user = get_user_by_username(conn, username)
    if not user or not verify_secret(password, user["password_hash"]):
        return None
    return user


def create_session(conn: Connection, user_id: str) -> str:
    session_id = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    conn.execute(
        """
        INSERT INTO sessions (id, user_id, created_at, expires_at)
        VALUES (?, ?, ?, ?)
        """,
        (session_id, user_id, now_iso(), expires_at.replace(microsecond=0).isoformat()),
    )
    return session_id


def rotate_api_token(conn: Connection, user_id: str) -> str:
    raw_token = secrets.token_urlsafe(32)
    conn.execute(
        "UPDATE users SET api_token_hash = ? WHERE id = ?",
        (hash_secret(raw_token), user_id),
    )
    return raw_token


def delete_session(conn: Connection, session_id: str) -> None:
    conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))


def get_user_by_session(conn: Connection, session_id: str | None) -> Row | None:
    if not session_id:
        return None
    row = conn.execute(
        """
        SELECT u.*
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.id = ? AND s.expires_at > ?
        """,
        (session_id, now_iso()),
    ).fetchone()
    return row


def get_user_by_bearer_token(conn: Connection, token: str | None) -> Row | None:
    if not token:
        return None
    users = conn.execute("SELECT * FROM users").fetchall()
    for user in users:
        if verify_secret(token, user["api_token_hash"]):
            return user
    return None


def get_user_by_username(conn: Connection, username: str) -> Row | None:
    return conn.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()


def get_user_by_id(conn: Connection, user_id: str) -> Row | None:
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
