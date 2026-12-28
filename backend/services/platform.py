"""Supabase, Groq, and encryption helpers for the Flask backend."""

from __future__ import annotations

import os
from typing import Any

import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from groq import Groq


SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
HTTP_TIMEOUT = 30


class ServiceError(Exception):
    def __init__(self, message: str, status: int = 500):
        super().__init__(message)
        self.status = status


def _response_json(response: requests.Response) -> Any:
    try:
        data = response.json()
    except ValueError:
        data = {"message": response.text[:500]}
    if not response.ok:
        message = data.get("msg") or data.get("message") or data.get("error_description") or data.get("error") or "Request failed"
        raise ServiceError(str(message), response.status_code)
    return data


def auth_request(method: str, path: str, *, payload=None, token=None, params=None):
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise ServiceError("Supabase is not configured on the backend.", 503)
    headers = {"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = requests.request(
        method,
        f"{SUPABASE_URL}/auth/v1/{path.lstrip('/')}",
        headers=headers,
        params=params,
        json=payload,
        timeout=HTTP_TIMEOUT,
    )
    if response.status_code == 204 or not response.content:
        if not response.ok:
            _response_json(response)
        return {}
    return _response_json(response)


def rest_request(method: str, table_or_rpc: str, *, params=None, payload=None, prefer=None):
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        raise ServiceError("Supabase database credentials are not configured on the backend.", 503)
    headers = {
        "apikey": SUPABASE_SERVICE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    response = requests.request(
        method,
        f"{SUPABASE_URL}/rest/v1/{table_or_rpc.lstrip('/')}",
        headers=headers,
        params=params,
        json=payload,
        timeout=HTTP_TIMEOUT,
    )
    if response.status_code == 204 or not response.content:
        if not response.ok:
            _response_json(response)
        return []
    return _response_json(response)


def public_user(user: dict | None):
    if not user:
        return None
    metadata = user.get("user_metadata") or user.get("user_metadata", {}) or {}
    return {"id": user.get("id"), "email": user.get("email"), "username": metadata.get("username")}


def get_user(token: str):
    data = auth_request("GET", "user", token=token)
    return data.get("user", data)


def encrypt_secret(value: str) -> str:
    raw = os.getenv("ENCRYPTION_KEY", "")
    try:
        key = bytes.fromhex(raw)
    except ValueError as exc:
        raise ServiceError("ENCRYPTION_KEY must be a 64-character hex string.", 500) from exc
    if len(key) != 32:
        raise ServiceError("ENCRYPTION_KEY must be a 64-character hex string.", 500)
    iv = os.urandom(12)
    combined = AESGCM(key).encrypt(iv, value.encode("utf-8"), None)
    ciphertext, tag = combined[:-16], combined[-16:]
    return f"{iv.hex()}:{tag.hex()}:{ciphertext.hex()}"


def decrypt_secret(ciphertext: str) -> str:
    raw = os.getenv("ENCRYPTION_KEY", "")
    try:
        key = bytes.fromhex(raw)
        iv_hex, tag_hex, body_hex = str(ciphertext).split(":", 2)
        if len(key) != 32:
            raise ValueError("bad key length")
        clear = AESGCM(key).decrypt(bytes.fromhex(iv_hex), bytes.fromhex(body_hex) + bytes.fromhex(tag_hex), None)
        return clear.decode("utf-8")
    except Exception as exc:
        raise ServiceError("Could not decrypt the saved API key. Confirm ENCRYPTION_KEY matches the original value.", 500) from exc


def profile_for(user_id: str):
    rows = rest_request("GET", "profiles", params={
        "id": f"eq.{user_id}",
        "select": "id,username,email,use_own_key,groq_api_key_encrypted,created_at,updated_at",
        "limit": "1",
    })
    return rows[0] if rows else None


def public_profile(profile: dict | None):
    if not profile:
        return None
    return {
        "id": profile.get("id"),
        "username": profile.get("username"),
        "email": profile.get("email"),
        "useOwnKey": bool(profile.get("use_own_key")),
        "hasGroqKey": bool(profile.get("groq_api_key_encrypted")),
        "createdAt": profile.get("created_at"),
        "updatedAt": profile.get("updated_at"),
    }


def groq_client(user_id: str | None = None):
    key = None
    if user_id and SUPABASE_SERVICE_KEY:
        try:
            profile = profile_for(user_id)
            if profile and profile.get("use_own_key") and profile.get("groq_api_key_encrypted"):
                key = decrypt_secret(profile["groq_api_key_encrypted"])
        except Exception:
            # Fall back to the platform key if a personal key is absent or unreadable.
            key = None
    key = key or os.getenv("GROQ_API_KEY")
    if not key:
        raise ServiceError("GROQ_API_KEY is not configured on the server or in user settings.", 503)
    return Groq(api_key=key, timeout=30, max_retries=2)


def call_groq(messages, *, user_id=None, temperature=0.6, max_tokens=800, json_mode=False):
    kwargs = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    response = groq_client(user_id).chat.completions.create(**kwargs)
    return response.choices[0].message.content or ""
