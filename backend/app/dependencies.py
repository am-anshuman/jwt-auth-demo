from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError

from app.database import get_db
from app.models.user import UserOut
from app.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)


async def get_current_user(token: str = Depends(oauth2_scheme)) -> UserOut:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if token is None:
        raise credentials_exception

    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise credentials_exception
        user_id = payload.get("sub")
        issued_at = payload.get("iat")
        if user_id is None or issued_at is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    db = get_db()
    try:
        user_doc = await db.users.find_one({"_id": ObjectId(user_id)})
    except InvalidId:
        raise credentials_exception

    if user_doc is None:
        raise credentials_exception

    # If the user has logged out since this token was issued, reject it even
    # though the JWT signature/expiry are still otherwise valid. Without this
    # check, access tokens would keep working for up to their full lifetime
    # after logout.
    invalid_before = user_doc.get("tokens_invalid_before")
    if invalid_before is not None:
        issued_at_dt = datetime.fromtimestamp(issued_at, tz=timezone.utc)
        if invalid_before.tzinfo is None:
            invalid_before = invalid_before.replace(tzinfo=timezone.utc)
        if issued_at_dt < invalid_before:
            raise credentials_exception

    return UserOut(**user_doc)