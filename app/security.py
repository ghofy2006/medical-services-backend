from datetime import datetime, timedelta, timezone
import base64, hashlib, hmac, secrets, struct, time
import jwt
from pwdlib import PasswordHash
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db import get_db
from app.models import User

password_hash = PasswordHash.recommended()
bearer_scheme = HTTPBearer(auto_error=False)

def hash_password(password: str) -> str:
    return password_hash.hash(password)

def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)

def create_access_token(user_id: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": user_id, "role": role, "iat": now, "exp": now + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id = payload.get("sub")
        if not user_id:
            raise unauthorized
    except jwt.PyJWTError:
        raise unauthorized
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise unauthorized
    return user

def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        if user.role.value in {"doctor", "pharmacist"} and not user.totp_enabled:
            raise HTTPException(status_code=403, detail="Professional two-factor authentication must be enabled at /auth/mfa/setup")
        return user
    return checker


def _mfa_cipher():
    key_material = settings.mfa_encryption_key or (settings.jwt_secret + ":development-only-mfa-key")
    key = base64.urlsafe_b64encode(hashlib.sha256(key_material.encode()).digest())
    return Fernet(key)

def encrypt_totp_secret(secret: str) -> str:
    return _mfa_cipher().encrypt(secret.encode()).decode()

def decrypt_totp_secret(encrypted: str) -> str:
    try:
        return _mfa_cipher().decrypt(encrypted.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("MFA secret cannot be decrypted; check that MFA_ENCRYPTION_KEY and the encryption configuration have not changed") from exc

def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")

def verify_totp(secret: str, code: str, at: int | None = None) -> bool:
    if not code or len(code) != 6 or not code.isdigit():
        return False
    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8))
    counter = int((at if at is not None else time.time()) // 30)
    for offset in (-1, 0, 1):
        msg = struct.pack(">Q", counter + offset)
        digest = hmac.new(key, msg, hashlib.sha1).digest()
        idx = digest[-1] & 0x0F
        binary = struct.unpack(">I", digest[idx:idx + 4])[0] & 0x7fffffff
        expected = str(binary % 1_000_000).zfill(6)
        if hmac.compare_digest(expected, code):
            return True
    return False
