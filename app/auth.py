from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .models import User


ROLES = {"admin", "dispatcher", "worker", "customer"}
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
TOKEN_TTL_SECONDS = 30 * 60


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=32,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64encode(salt)}${_b64encode(digest)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = encoded.split("$", 5)
        if scheme != "scrypt":
            return False
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=_b64decode(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=32,
        )
        return hmac.compare_digest(actual, _b64decode(expected))
    except (ValueError, TypeError):
        return False


class TokenCodec:
    def __init__(self, secret: str) -> None:
        if len(secret) < 32:
            raise ValueError("JWT secret must contain at least 32 characters")
        self._secret = secret.encode("utf-8")

    def issue(self, user_id: int, now: int | None = None) -> str:
        issued_at = int(time.time()) if now is None else now
        header = {"alg": "HS256", "typ": "JWT"}
        payload = {
            "sub": str(user_id),
            "iat": issued_at,
            "exp": issued_at + TOKEN_TTL_SECONDS,
        }
        unsigned = (
            _b64encode(json.dumps(header, separators=(",", ":")).encode())
            + "."
            + _b64encode(json.dumps(payload, separators=(",", ":")).encode())
        )
        signature = hmac.new(
            self._secret, unsigned.encode("ascii"), hashlib.sha256
        ).digest()
        return f"{unsigned}.{_b64encode(signature)}"

    def decode(self, token: str, now: int | None = None) -> dict[str, Any]:
        try:
            header_text, payload_text, signature_text = token.split(".")
            unsigned = f"{header_text}.{payload_text}"
            expected = hmac.new(
                self._secret, unsigned.encode("ascii"), hashlib.sha256
            ).digest()
            if not hmac.compare_digest(expected, _b64decode(signature_text)):
                raise ValueError("signature mismatch")
            header = json.loads(_b64decode(header_text))
            payload = json.loads(_b64decode(payload_text))
            current = int(time.time()) if now is None else now
            if header != {"alg": "HS256", "typ": "JWT"}:
                raise ValueError("unsupported token")
            if int(payload["exp"]) <= current:
                raise ValueError("token expired")
            int(payload["sub"])
            return payload
        except (KeyError, ValueError, TypeError, json.JSONDecodeError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            ) from None


@dataclass(frozen=True)
class Identity:
    id: int
    username: str
    role: str
    customer_id: int | None


bearer = HTTPBearer(auto_error=False)


def current_identity(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> Identity:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = request.app.state.token_codec.decode(credentials.credentials)
    factory = request.app.state.session_factory
    with factory() as db:
        user = db.get(User, int(payload["sub"]))
        if user is None or not user.active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="user is inactive or missing",
            )
        return Identity(
            id=user.id,
            username=user.username,
            role=user.role,
            customer_id=user.customer_id,
        )


def require_roles(*roles: str):
    def dependency(identity: Identity = Depends(current_identity)) -> Identity:
        if identity.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="role is not allowed",
            )
        return identity

    return dependency


def require_customer_access(identity: Identity, customer_id: int) -> None:
    if identity.role == "customer" and identity.customer_id != customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="customer data is outside your scope",
        )
