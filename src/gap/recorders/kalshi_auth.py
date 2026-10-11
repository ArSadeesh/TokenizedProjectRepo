"""Kalshi request signing.

Kalshi wants three headers on every authenticated request, including the
WebSocket handshake: the key ID, a millisecond timestamp, and an RSA-PSS
(SHA-256) signature of timestamp + HTTP method + path, base64-encoded.
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from ..timeutil import now_ms


def load_private_key(path: str | Path) -> rsa.RSAPrivateKey:
    data = Path(path).expanduser().read_bytes()
    return serialization.load_pem_private_key(data, password=None)


def sign(key: rsa.RSAPrivateKey, timestamp_ms: int, method: str, path: str) -> str:
    message = f"{timestamp_ms}{method.upper()}{path.split('?')[0]}".encode()
    signature = key.sign(
        message,
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256(),
    )
    return base64.b64encode(signature).decode()


def auth_headers(key_id: str, key: rsa.RSAPrivateKey, method: str, path: str,
                 timestamp_ms: int | None = None) -> dict[str, str]:
    ts = timestamp_ms if timestamp_ms is not None else now_ms()
    return {
        "KALSHI-ACCESS-KEY": key_id,
        "KALSHI-ACCESS-SIGNATURE": sign(key, ts, method, path),
        "KALSHI-ACCESS-TIMESTAMP": str(ts),
    }


def load_env(path: str | Path = ".env") -> None:
    """Minimal .env reader so we do not need python-dotenv."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def credentials_from_env() -> tuple[str, rsa.RSAPrivateKey]:
    load_env()
    key_id = os.environ.get("KALSHI_KEY_ID")
    key_path = os.environ.get("KALSHI_PRIVATE_KEY_PATH")
    if not key_id or not key_path:
        raise SystemExit("Set KALSHI_KEY_ID and KALSHI_PRIVATE_KEY_PATH in .env (see .env.example)")
    return key_id, load_private_key(key_path)
