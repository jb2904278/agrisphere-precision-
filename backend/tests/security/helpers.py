"""
ADDED (Story 5, Sub-Issue 5.4 - Security Test Suite):
Plain helpers for the security tests (not fixtures, so test modules can
import them directly).
"""
import base64
import json

PASSWORD = "Corn-Field#2026-north"


def b64(data) -> str:
    """base64url without padding, as JWT segments are written."""
    raw = data if isinstance(data, bytes) else json.dumps(data, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(segment: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
