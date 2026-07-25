import logging
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import settings
from app.database import get_db
from app.models.token import AccessToken
from app.models.user import UserCreate, UserOut
from app.security import (
    create_access_token,
    generate_refresh_token,
    get_password_hash,
    hash_refresh_token,
    refresh_token_expiry,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)

REFRESH_COOKIE_NAME = "refresh_token"


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        httponly=True,  # not readable by JS - main XSS mitigation for this token
        secure=settings.cookie_secure,  # only sent over HTTPS in production
        samesite="strict",
        domain=settings.cookie_domain,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        path="/auth",  # only sent to auth endpoints, not the whole API
    )


async def _issue_tokens(response: Response, user_id: str) -> AccessToken:
    db = get_db()

    access_token, expires_in = create_access_token(user_id)

    raw_refresh = generate_refresh_token()
    await db.refresh_tokens.insert_one(
        {
            "token_hash": hash_refresh_token(raw_refresh),
            "user_id": ObjectId(user_id),
            "expires_at": refresh_token_expiry(),
            "revoked": False,
            "created_at": datetime.now(timezone.utc),
        }
    )
    _set_refresh_cookie(response, raw_refresh)

    return AccessToken(access_token=access_token, expires_in=expires_in)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register(request: Request, user: UserCreate):
    db = get_db()

    if await db.users.find_one({"username": user.username}):
        raise HTTPException(status_code=400, detail="Username already registered")
    if await db.users.find_one({"email": user.email}):
        raise HTTPException(status_code=400, detail="Email already registered")

    doc = {
        "username": user.username,
        "email": user.email,
        "hashed_password": get_password_hash(user.password),
        "created_at": datetime.now(timezone.utc),
    }
    result = await db.users.insert_one(doc)
    doc["_id"] = result.inserted_id
    return UserOut(**doc)


@router.post("/login", response_model=AccessToken)
@limiter.limit("10/minute")
async def login(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    db = get_db()
    user_doc = await db.users.find_one({"username": form_data.username})

    # Same error for "no such user" and "wrong password" - don't reveal which.
    if not user_doc or not verify_password(form_data.password, user_doc["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return await _issue_tokens(response, str(user_doc["_id"]))


@router.post("/refresh", response_model=AccessToken)
@limiter.limit("20/minute")
async def refresh(request: Request, response: Response):
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")

    db = get_db()
    token_hash = hash_refresh_token(raw_refresh)
    token_doc = await db.refresh_tokens.find_one({"token_hash": token_hash})

    is_invalid = (
        not token_doc
        or token_doc["revoked"]
        or token_doc["expires_at"] < datetime.now(timezone.utc)
    )
    if is_invalid:
        if token_doc:
            # A revoked/expired token being reused could mean it was stolen -
            # revoke the whole family for this user as a precaution.
            await db.refresh_tokens.update_many(
                {"user_id": token_doc["user_id"]}, {"$set": {"revoked": True}}
            )
        response.delete_cookie(REFRESH_COOKIE_NAME, path="/auth")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    # Rotation: this token is now single-use. Revoke it, issue a fresh pair.
    await db.refresh_tokens.update_one({"_id": token_doc["_id"]}, {"$set": {"revoked": True}})

    return await _issue_tokens(response, str(token_doc["user_id"]))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response):
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        db = get_db()
        token_hash = hash_refresh_token(raw_refresh)
        token_doc = await db.refresh_tokens.find_one({"token_hash": token_hash})

        await db.refresh_tokens.update_one({"token_hash": token_hash}, {"$set": {"revoked": True}})

        if token_doc:
            # Invalidate any access tokens already issued to this user, not
            # just the refresh token - otherwise a still-valid access token
            # keeps working until it naturally expires, even after logout.
            await db.users.update_one(
                {"_id": token_doc["user_id"]},
                {"$set": {"tokens_invalid_before": datetime.now(timezone.utc)}},
            )
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/auth")