"""JWT Authentication, HMAC-SHA256 OTP Handling, and Role-Based Access Control (RBAC)."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Callable, Iterable, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.models import AuditLog, OTPCode, User

security = HTTPBearer(auto_error=False)

VALID_ROLES = {"admin", "dispatcher", "analyst", "driver", "passenger", "viewer"}


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )
    except Exception:
        return False


def hash_otp(identifier: str, otp_code: str, purpose: str) -> str:
    msg = f"{identifier.lower()}:{purpose}:{otp_code}".encode("utf-8")
    return hmac.new(
        settings.OTP_SECRET_KEY.encode("utf-8"),
        msg,
        hashlib.sha256,
    ).hexdigest()


def generate_and_store_otp(db: Session, identifier: str, purpose: str = "login") -> str:
    """Create a cryptographically random 6-digit OTP and store only its HMAC-SHA256 digest."""
    # Invalidate prior unused OTPs for this identifier/purpose
    db.query(OTPCode).filter(
        OTPCode.identifier == identifier.lower(),
        OTPCode.purpose == purpose,
        OTPCode.consumed == False,
    ).update({OTPCode.consumed: True})

    code = f"{secrets.randbelow(1000000):06d}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)
    entry = OTPCode(
        identifier=identifier.lower(),
        purpose=purpose,
        otp_hash=hash_otp(identifier, code, purpose),
        attempts=0,
        expires_at=expires,
        consumed=False,
    )
    db.add(entry)
    db.commit()
    return code


def verify_stored_otp(db: Session, identifier: str, otp_code: str, purpose: str = "login") -> bool:
    """Verify OTP against stored HMAC digest with expiry and max-attempt enforcement."""
    record = (
        db.query(OTPCode)
        .filter(
            OTPCode.identifier == identifier.lower(),
            OTPCode.purpose == purpose,
            OTPCode.consumed == False,
        )
        .order_by(OTPCode.created_at.desc())
        .first()
    )
    if not record:
        return False

    now = datetime.now(timezone.utc)
    exp = record.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if now > exp:
        record.consumed = True
        db.commit()
        return False

    if record.attempts >= 5:
        record.consumed = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded. Request a new code.",
        )

    expected_hash = hash_otp(identifier, otp_code, purpose)
    if not hmac.compare_digest(record.otp_hash, expected_hash):
        record.attempts += 1
        db.commit()
        return False

    record.consumed = True
    db.commit()
    return True


def create_access_token(user: User, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_mobile_verification_token(
    mobile_number: str, purpose: str = "driver_mobile_verified"
) -> str:
    """Short-lived proof token issued only after mobile OTP verification succeeds."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=20)
    payload = {
        "purpose": purpose,
        "mobile": mobile_number,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_mobile_verification_token(
    token: str, expected_mobile: str, purpose: str = "driver_mobile_verified"
) -> bool:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return (
            payload.get("purpose") == purpose
            and payload.get("mobile") == expected_mobile
        )
    except Exception:
        return False


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        )


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )
    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def require_roles(allowed_roles: Iterable[str]) -> Callable:
    allowed = set(allowed_roles)

    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(sorted(allowed))}",
            )
        return current_user

    return _role_checker


def log_audit(
    db: Session,
    user: Optional[User],
    action: str,
    resource: str,
    details: str,
) -> None:
    entry = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else "system",
        action=action,
        resource=resource,
        details=details,
    )
    db.add(entry)
    db.commit()
