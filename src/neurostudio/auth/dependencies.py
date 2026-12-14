"""HTTP authentication shared by the account router and protected API."""

from __future__ import annotations

import secrets

from fastapi import Request
from fastapi.responses import JSONResponse

from .contracts import AuthenticatedUser, AuthError, AuthService


def auth_error_response(error: AuthError) -> JSONResponse:
    return JSONResponse(
        {"code": error.code, "detail": error.detail},
        status_code=error.status_code,
        headers={"Cache-Control": "no-store"},
    )


def require_csrf(request: Request) -> None:
    cookie = request.cookies.get("neuro_session", "")
    header = request.headers.get("X-NeuroStudio", "")
    if not cookie or not secrets.compare_digest(cookie.encode(), header.encode()):
        raise AuthError("CSRF_REJECTED", "Tải lại trang và thử lại.", 403)


def account_token(request: Request) -> str:
    authorization = request.headers.get("authorization")
    if authorization is not None:
        scheme, _, credentials = authorization.partition(" ")
        if scheme.lower() != "bearer" or len(credentials.split()) != 1:
            raise AuthError("TOKEN_INVALID", "Thông tin xác thực không hợp lệ.")
        return credentials.strip()
    token = request.cookies.get("neuro_auth")
    if not token:
        raise AuthError("AUTH_REQUIRED", "Vui lòng đăng nhập.")
    if request.method not in {"GET", "HEAD"}:
        require_csrf(request)
    return token


def authenticate(request: Request, service: AuthService) -> AuthenticatedUser:
    return service.verify_token(account_token(request))


def get_current_user(request: Request) -> AuthenticatedUser:
    return authenticate(request, request.app.state.auth_service)
