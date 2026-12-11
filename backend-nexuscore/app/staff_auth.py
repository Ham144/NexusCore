from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time

from fastapi import HTTPException, Request

from app.config import Settings

USER_RE = re.compile(r"^[a-z0-9._-]{1,64}$")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def sign_jwt(payload: dict, secret: str, ttl: int) -> str:
    if not secret:
        raise HTTPException(status_code=500, detail="JWT_SECRET kosong di env NexusCore")
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = {**payload, "exp": int(time.time()) + ttl}
    chunk = _b64(json.dumps(body, separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), f"{header}.{chunk}".encode(), hashlib.sha256).digest()
    return f"{header}.{chunk}.{_b64(sig)}"


def read_jwt(token: str, secret: str) -> dict:
    try:
        header, chunk, sig = token.split(".")
        expect = hmac.new(secret.encode(), f"{header}.{chunk}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64(expect), sig):
            raise ValueError("bad sig")
        payload = json.loads(_unb64(chunk))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="invalid or expired token") from exc
    if int(payload.get("exp") or 0) < int(time.time()):
        raise HTTPException(status_code=401, detail="invalid or expired token")
    return payload


def bearer(request: Request) -> str:
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.cookies.get("access_token") or ""


def ldap_profile(username: str, password: str, settings: Settings) -> dict:
    if not USER_RE.match(username):
        raise HTTPException(status_code=400, detail="username tidak valid")
    if not settings.ad_host or not settings.ad_search_base:
        raise HTTPException(status_code=500, detail="AD_HOST atau AD_SEARCH_BASE kosong")
    import ldap3

    port = int(re.sub(r"\D.*", "", str(settings.ad_port)) or "389")
    server = ldap3.Server(settings.ad_host, port=port, get_info=ldap3.NONE, connect_timeout=5)
    bind = f"{settings.ad_domain}\\{username}"
    try:
        conn = ldap3.Connection(
            server,
            user=bind,
            password=password,
            auto_bind=True,
            auto_referrals=False,
            read_only=True,
            receive_timeout=8,
        )
    except ldap3.core.exceptions.LDAPException as exc:
        raise HTTPException(status_code=400, detail="LDAP menolak kredensial") from exc
    safe_user = ldap3.utils.conv.escape_filter_chars(username)
    try:
        conn.search(
            settings.ad_search_base,
            f"(sAMAccountName={safe_user})",
            attributes=["description", "displayName", "mail", "physicalDeliveryOfficeName"],
        )
    except ldap3.core.exceptions.LDAPException as exc:
        raise HTTPException(status_code=400, detail="LDAP menolak kredensial") from exc
    entry = conn.entries[0] if conn.entries else None

    def attr(name: str) -> str:
        if entry is None or name not in entry:
            return ""
        value = entry[name].value
        if isinstance(value, list):
            value = value[0] if value else ""
        return str(value or "").strip()

    return {
        "username": username,
        "displayName": attr("displayName") or username,
        "description": attr("description"),
        "mail": attr("mail"),
        "office": attr("physicalDeliveryOfficeName"),
    }
