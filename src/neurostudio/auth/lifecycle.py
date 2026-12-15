"""Credential changes and account closure share one verified identity."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..personal_data import drain_removals, erase_personal_data
from .contracts import AuthError
from .dependencies import get_current_user
from .routes import (
    AccountRoute,
    Credentials,
    Registration,
    Trimmed,
    check_browser_write,
)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class EmailInput(Strict):
    email: Trimmed = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def email_format(cls, value):
        return Registration.validate_email(value)


class UpdateEmail(EmailInput, Credentials):
    pass


class Link(Strict):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$")


class Verification(Link, Credentials):
    pass


class Reset(Verification):
    password: str = Field(min_length=8, max_length=128)


class Closure(Credentials):
    username: Trimmed = Field(min_length=3, max_length=32)


def forget_cookie(request, response):
    response.delete_cookie(
        "neuro_auth",
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https" or request.app.state.secure_cookies,
    )


def delivery(sent):
    if sent is None:
        raise AuthError(
            "EMAIL_UNAVAILABLE", "Chưa gửi được email. Vui lòng thử lại.", 503
        )
    if not sent:
        raise AuthError("EMAIL_WAIT", "Vui lòng chờ một phút trước khi gửi lại.", 429)
    return {"accepted": True}


def create_lifecycle_router(users, service, store, actions):
    router = APIRouter(prefix="/api/v1/auth", route_class=AccountRoute)

    def authenticate(current, password):
        user = users.get_by_id(current.id)
        if not user or not service.verify_password(password, user.password_hash):
            raise AuthError("INCORRECT_PASSWORD", "Mật khẩu hiện tại không đúng.", 422)
        return user

    @router.post("/sign-out-all")
    def sign_out_all(
        body: Credentials,
        request: Request,
        response: Response,
        current=Depends(get_current_user),
    ):
        user = authenticate(current, body.password)
        with store.connect(write=True) as db:
            if not db.execute(
                "UPDATE users SET session_version=session_version+1 WHERE id=? AND session_version=?",
                (user.id, user.session_version),
            ).rowcount:
                raise AuthError("TOKEN_EXPIRED", "Đăng nhập lại để tiếp tục.")
        forget_cookie(request, response)
        return {"logged_out": True}

    @router.post("/close-account")
    def close_account(
        body: Closure,
        request: Request,
        response: Response,
        current=Depends(get_current_user),
    ):
        user = authenticate(current, body.password)
        if user.username != body.username:
            raise AuthError(
                "USERNAME_MISMATCH", "Nhập chính xác tên đăng nhập để xác nhận.", 422
            )
        workspace = store.for_owner(user.id)
        with store.connect(write=True) as db:
            erase_personal_data(db, workspace)
            if not db.execute(
                "DELETE FROM users WHERE id=? AND session_version=?",
                (user.id, user.session_version),
            ).rowcount:
                raise AuthError("TOKEN_EXPIRED", "Đăng nhập lại để tiếp tục.")
        pending = drain_removals(workspace)
        forget_cookie(request, response)
        return {"closed": True, "pending_files": pending}

    if actions is None:
        return router

    @router.post("/resend-verification", status_code=202)
    def resend(current=Depends(get_current_user)):
        user = users.get_by_id(current.id)
        if not user or actions.verified(user):
            raise AuthError("ALREADY_VERIFIED", "Email đã được xác minh.", 409)
        return delivery(actions.issue(user, "verify"))

    @router.post("/change-email", status_code=202)
    def change_email(body: UpdateEmail, current=Depends(get_current_user)):
        user = authenticate(current, body.password)
        if users.get_by_email(body.email):
            raise AuthError("EMAIL_UNAVAILABLE", "Địa chỉ email không khả dụng.", 409)
        return delivery(actions.issue(user, "change", body.email))

    @router.post(
        "/forgot-password", status_code=202, dependencies=[Depends(check_browser_write)]
    )
    def forgot(body: EmailInput, background: BackgroundTasks):
        # Identical response, including when the address is unknown, recently
        # requested, ineligible, or temporarily unreachable.
        background.add_task(actions.forgot, users, body.email)
        return {"accepted": True}

    def apply_link(request, response, body, purpose):
        owner = None
        if token := request.cookies.get("neuro_auth"):
            try:
                owner = service.verify_token(token).id
            except AuthError:
                pass
        updated = actions.finish(
            service, purpose, body.token, getattr(body, "password", None)
        )
        if updated == owner:
            forget_cookie(request, response)
        return {"completed": True}

    @router.post("/verify-email", dependencies=[Depends(check_browser_write)])
    def verify(body: Verification, request: Request, response: Response):
        return apply_link(request, response, body, "verify")

    @router.post("/reset-password", dependencies=[Depends(check_browser_write)])
    def reset(body: Reset, request: Request, response: Response):
        return apply_link(request, response, body, "reset")

    @router.post("/confirm-email", dependencies=[Depends(check_browser_write)])
    def confirm(body: Link, request: Request, response: Response):
        return apply_link(request, response, body, "change")

    return router
