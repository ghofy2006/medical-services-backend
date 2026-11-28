from fastapi import Request, Response, Depends
from sqlalchemy.orm import Session
import jwt
from app.db import get_db
from app.core.config import settings
from app.models import AuditLog, User


def log_api_access(request: Request, response: Response, db: Session = Depends(get_db)):
    """Record API access without request bodies, query values, or patient content."""
    user_id = None
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            payload = jwt.decode(auth[7:].strip(), settings.jwt_secret, algorithms=[settings.jwt_algorithm])
            user_id = payload.get("sub")
        except jwt.PyJWTError:
            user_id = None
    error_status = None
    try:
        yield
    except Exception as exc:
        error_status = getattr(exc, "status_code", 422 if exc.__class__.__name__ == "RequestValidationError" else 500)
        raise
    finally:
        status_code = error_status if error_status is not None else (response.status_code or 200)
        if status_code >= 400:
            db.rollback()
        if user_id and db.get(User, user_id) is None:
            user_id = None
        db.add(AuditLog(user_id=user_id, action="api.access", resource=request.url.path,
                        method=request.method, status_code=status_code))
        db.commit()
