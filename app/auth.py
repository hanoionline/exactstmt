from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import HTTPException, Request, Response

from app.config import settings
from app.database import db

COOKIE_NAME = "ex_session"
GUEST_COOKIE = "ex_guest"


def create_access_token(user_id: int, email: str, is_admin: bool) -> str:
    payload = {
        "sub": str(user_id),
        "email": email,
        "adm": is_admin,
        "exp": datetime.now(timezone.utc) + timedelta(days=14),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except Exception:
        return None


def set_session_cookie(response: Response, user: dict[str, Any]) -> None:
    token = create_access_token(user["id"], user["email"], bool(user.get("is_admin")))
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=14 * 86400,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


def get_current_user_optional(request: Request) -> dict[str, Any] | None:
    # 1. Check Bearer API Key (for Pro Business REST API)
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer ex_live_"):
        key = auth_header.removeprefix("Bearer ").strip()
        return db.get_user_by_api_key(key)

    # 2. Check HttpOnly JWT cookie
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    data = decode_access_token(token)
    if not data or not data.get("sub"):
        return None
    return db.get_user_by_id(int(data["sub"]))


def require_user(request: Request) -> dict[str, Any]:
    user = get_current_user_optional(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required / Vui lòng đăng nhập.")
    return user


def require_admin(request: Request) -> dict[str, Any]:
    user = require_user(request)
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return user


def get_guest_key(request: Request) -> str:
    cookie_gid = request.cookies.get(GUEST_COOKIE)
    client_ip = request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or (
        request.client.host if request.client else "127.0.0.1"
    )
    raw = f"{client_ip}:{cookie_gid or 'anon'}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
