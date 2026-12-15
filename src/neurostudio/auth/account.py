"""Account settings, separate from the shared register/login API."""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .contracts import AuthenticatedUser, AuthError, AuthService
from .dependencies import get_current_user
from .repository import SQLiteUserRepository
from .routes import AccountRoute, Trimmed, public_user


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    display_name: Trimmed = Field(min_length=1, max_length=80)


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("Empty password")
        return value


def create_account_router(
    users: SQLiteUserRepository, service: AuthService
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/auth", route_class=AccountRoute)

    @router.patch("/me")
    def update_profile(
        body: Profile,
        request: Request,
        current: AuthenticatedUser = Depends(get_current_user),
    ):
        user = users.set_display_name(current.id, body.display_name)
        return {"user": public_user(user, request), "expires_at": current.expires_at}

    @router.post("/password")
    def change_password(
        body: PasswordChange,
        request: Request,
        response: Response,
        current: AuthenticatedUser = Depends(get_current_user),
    ):
        user = users.get_by_id(current.id)
        if not user or not service.verify_password(
            body.current_password, user.password_hash
        ):
            raise AuthError("INCORRECT_PASSWORD", "Mật khẩu hiện tại không đúng.", 422)
        if body.new_password == body.current_password:
            raise AuthError(
                "PASSWORD_UNCHANGED", "Chọn mật khẩu khác mật khẩu hiện tại.", 422
            )
        if not users.change_password(user, service.hash_password(body.new_password)):
            raise AuthError("TOKEN_EXPIRED", "Đăng nhập lại để tiếp tục.")
        response.delete_cookie(
            "neuro_auth",
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https" or request.app.state.secure_cookies,
        )
        return {"logged_out": True}

    return router
