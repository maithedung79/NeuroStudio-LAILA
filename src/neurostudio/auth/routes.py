"""Account endpoints. All persistence and signing are supplied by the caller."""

from __future__ import annotations

import re
import secrets
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from .contracts import (
    AuthError,
    AuthService,
    DuplicateUserError,
    UserRecord,
    UserRepository,
)
from .dependencies import (
    account_token,
    auth_error_response,
    check_expected_account,
    require_csrf,
)


class AccountRoute(APIRoute):
    """Keep the standalone router's errors uniform and never echo input values."""

    def get_route_handler(self):
        handler = super().get_route_handler()
        action = self.path.rsplit("/", 1)[-1]

        async def handle(request: Request) -> Response:
            throttle = getattr(request.app.state, "auth_throttle", None)
            if throttle and action in throttle.LIMITS:
                # Use the ASGI peer, never parse arbitrary forwarding headers here.
                peer = request.client.host if request.client else "unknown"
                delay = throttle.retry_after(action, peer)
                if delay:
                    return JSONResponse(
                        {
                            "code": "AUTH_RATE_LIMITED",
                            "detail": "Quá nhiều yêu cầu. Vui lòng thử lại sau một phút.",
                        },
                        status_code=429,
                        headers={
                            "Retry-After": str(delay),
                            "Cache-Control": "no-store",
                        },
                    )
            try:
                response = await handler(request)
            except AuthError as error:
                return auth_error_response(error)
            except RequestValidationError as error:
                body = {
                    "code": "VALIDATION_ERROR",
                    "detail": "Kiểm tra lại thông tin đã nhập.",
                }
                loc = error.errors()[0]["loc"]
                if len(loc) == 2 and loc[1] in {
                    "username",
                    "email",
                    "password",
                    "display_name",
                    "identifier",
                    "current_password",
                    "new_password",
                }:
                    body["field"] = loc[1]
                response = JSONResponse(body, status_code=422)
            response.headers["Cache-Control"] = "no-store"
            return response

        return handle


Trimmed = Annotated[str, StringConstraints(strip_whitespace=True)]
_EMAIL_LOCAL = re.compile(r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+")
_DOMAIN_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Empty password")
        return value


class Registration(Credentials):
    username: Trimmed = Field(pattern=r"^[a-zA-Z0-9_.-]{3,32}$")
    email: Trimmed = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    display_name: Trimmed = Field(default="", max_length=80)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        local, _, domain = value.partition("@")
        labels = domain.split(".")
        if (
            not _EMAIL_LOCAL.fullmatch(local)
            or local.startswith(".")
            or local.endswith(".")
            or ".." in local
            or len(labels) < 2
            or not all(_DOMAIN_LABEL.fullmatch(label) for label in labels)
        ):
            raise ValueError("Invalid email")
        return value.lower()


class Login(Credentials):
    identifier: Trimmed = Field(min_length=1, max_length=254)


def public_user(user: UserRecord, request: Request | None = None) -> dict:
    result = {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "display_name": user.display_name,
        "created_at": user.created_at,
    }
    if request and (actions := getattr(request.app.state, "email_actions", None)):
        result["email_verified"] = actions.verified(user)
    return result


def check_browser_write(request: Request) -> None:
    if "neuro_session" in request.cookies or "neuro_auth" in request.cookies:
        require_csrf(request)


def create_auth_router(
    user_repo: UserRepository, auth_service: AuthService
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/auth", route_class=AccountRoute)
    # Use the same password work for unknown identifiers and incorrect passwords.
    dummy_hash = auth_service.hash_password(secrets.token_urlsafe(32))

    def signed_in(user: UserRecord, request: Request, response: Response) -> dict:
        token, expires_at = auth_service.issue_token(user)
        response.set_cookie(
            "neuro_auth",
            token,
            httponly=True,
            samesite="strict",
            path="/",
            secure=request.url.scheme == "https"
            or getattr(request.app.state, "secure_cookies", False),
        )
        return {
            "user": public_user(user, request),
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires_at,
        }

    @router.post(
        "/register", status_code=201, dependencies=[Depends(check_browser_write)]
    )
    def register(
        body: Registration,
        request: Request,
        response: Response,
        background: BackgroundTasks,
    ) -> dict:
        try:
            user = user_repo.create_user(
                username=body.username,
                email=body.email,
                password_hash=auth_service.hash_password(body.password),
                display_name=body.display_name or body.username,
            )
        except DuplicateUserError as error:
            detail = {
                "code": "USER_ALREADY_EXISTS",
                "detail": "Tên đăng nhập hoặc email đã tồn tại.",
            }
            if error.field in {"email", "username"}:
                detail["field"] = error.field
            return JSONResponse(detail, status_code=409)
        if actions := getattr(request.app.state, "email_actions", None):
            actions.enroll(user)
            background.add_task(actions.issue, user, "verify")
        return signed_in(user, request, response)

    @router.post("/login", dependencies=[Depends(check_browser_write)])
    def login(body: Login, request: Request, response: Response) -> dict:
        user = user_repo.get_by_identifier(body.identifier.lower())
        verified = auth_service.verify_password(
            body.password, user.password_hash if user else dummy_hash
        )
        if not user or not verified:
            raise AuthError("INVALID_CREDENTIALS", "Thông tin đăng nhập không đúng.")
        return signed_in(user, request, response)

    @router.get("/me")
    def me(request: Request, token: str = Depends(account_token)) -> dict:
        current = auth_service.verify_token(token)
        check_expected_account(request, current)
        user = user_repo.get_by_id(current.id)
        if not user:
            raise AuthError("TOKEN_INVALID", "Tài khoản không còn tồn tại.")
        return {"user": public_user(user, request), "expires_at": current.expires_at}

    @router.post("/logout")
    def logout(
        request: Request, response: Response, token: str = Depends(account_token)
    ) -> dict:
        check_expected_account(request, auth_service.verify_token(token))
        auth_service.revoke_token(token)
        if request.cookies.get("neuro_auth") == token:
            response.delete_cookie(
                "neuro_auth",
                path="/",
                httponly=True,
                samesite="strict",
                secure=request.url.scheme == "https"
                or getattr(request.app.state, "secure_cookies", False),
            )
        return {"logged_out": True}

    return router
