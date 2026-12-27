import os
from datetime import UTC, datetime, timedelta
from secrets import compare_digest

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.schemas import Login, Token

SECRET = os.environ["JWT_SECRET"]
PASSWORD = os.environ["ADMIN_PASSWORD"]
LIFETIME = 1800
bearer = HTTPBearer(auto_error=False, description="Вставьте access_token из POST /login")

if len(SECRET) < 32 or len(PASSWORD) < 12:
    raise RuntimeError("JWT_SECRET должен содержать от 32 символов, ADMIN_PASSWORD от 12")


def unauthorized() -> HTTPException:
    return HTTPException(401, "Требуется авторизация", headers={"WWW-Authenticate": "Bearer"})


def issue_token(login: Login) -> Token:
    password = login.password.get_secret_value()
    if login.username != "admin" or not compare_digest(password.encode(), PASSWORD.encode()):
        raise unauthorized()
    expires = datetime.now(UTC) + timedelta(seconds=LIFETIME)
    token = jwt.encode({"sub": "admin", "exp": expires}, SECRET, algorithm="HS256")
    return Token(access_token=token, expires_in=LIFETIME)


def require_admin(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        raise unauthorized()
    try:
        payload = jwt.decode(
            credentials.credentials, SECRET, algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
    except jwt.InvalidTokenError:
        raise unauthorized() from None
    if payload["sub"] != "admin":
        raise HTTPException(403, "Требуются права администратора")
