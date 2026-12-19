#!/usr/bin/env python3
"""FastAPI application for User and Profile management."""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field

from auth_models import UserResponse
from profile_models import ProfileResponse


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginInput(StrictInput):
    email: str
    password: str


class RegisterInput(StrictInput):
    email: str
    password: str
    name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=500)


class ForgotPasswordInput(StrictInput):
    email: str | None = None


class ResetPasswordInput(StrictInput):
    token: str = Field(min_length=1)
    new_password: str = Field(min_length=6, max_length=128)


class ChangePasswordInput(StrictInput):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


class UserUpdateInput(StrictInput):
    email: str | None = Field(default=None, min_length=1, max_length=254)
    password: str | None = Field(default=None, min_length=6, max_length=128)
    is_active: bool | None = None
    role: str | None = None


class ProfileUpdateInput(StrictInput):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=500)


class MessageResponse(BaseModel):
    message: str


class LoginUserResponse(BaseModel):
    id: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    user: LoginUserResponse


class RegistrationUserResponse(BaseModel):
    id: str
    is_active: bool
    role: str
    created_at: str


class RegistrationResponse(BaseModel):
    user: RegistrationUserResponse
    profile: ProfileResponse


class UserWithProfileResponse(UserResponse):
    profile: ProfileResponse | None = None


class UserListProfileResponse(BaseModel):
    """Small profile projection for user-list consumers."""

    name: str | None = None
    phone: str | None = None


class UserListItemResponse(BaseModel):
    """Minimal identity/contact data for authenticated user listings."""

    id: str
    email: str
    is_active: bool
    role: str
    profile: UserListProfileResponse | None = None


class DeleteResponse(BaseModel):
    deleted: str

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from auth import create_access_token, get_current_user
from auth_models import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    UserCreate,
    UserUpdate,
)
from auth_service import UserService
from password_reset import PasswordResetService, send_password_reset_email
from profile_models import ProfileCreate, ProfileUpdate
from profile_service import ProfileService
from database import init_db, seed_inventory
from routers.inventory import router as inventory_router
from routers.telemetry import router as telemetry_router
from reporting.routers import router as reporting_router
from schemas import APIErrorResponse, API_ERROR_RESPONSES

HOST = "0.0.0.0"
PORT = 8002


def _cors_origins() -> list[str]:
    configured = os.environ.get("NEXOVA_CORS_ORIGINS")
    if configured is None:
        configured = os.environ.get(
            "NEXOVA_CORS_ORIGIN",
            "http://localhost:3000,http://localhost:3001",
        )

    origins = [
        origin.strip().rstrip("/")
        for origin in configured.split(",")
        if origin.strip()
    ]
    return origins or ["http://localhost:3000", "http://localhost:3001"]


CORS_ALLOWED_ORIGINS = _cors_origins()
ALLOWED_ORIGIN = CORS_ALLOWED_ORIGINS[0]


@asynccontextmanager
async def lifespan(application: FastAPI):
    del application
    if init_db():
        try:
            seed_inventory()
        except SQLAlchemyError:
            pass
    yield


def safe_validation_errors(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    safe: list[dict[str, Any]] = []
    for err in errors:
        entry: dict[str, Any] = {}
        for key, value in err.items():
            if key == "ctx" and isinstance(value, dict):
                entry[key] = {
                    nested_key: str(nested_value)
                    if not isinstance(
                        nested_value,
                        (str, int, float, bool, type(None)),
                    )
                    else nested_value
                    for nested_key, nested_value in value.items()
                }
            else:
                entry[key] = value
        safe.append(entry)
    return safe


def error_response(status: int, message: str, details: Any = None) -> JSONResponse:
    payload: dict[str, Any] = {"error": message}
    if details is not None:
        payload["details"] = details
    return JSONResponse(status_code=status, content=payload)


class UserHandler:
    """Compatibility container for shared services and existing test setup."""

    user_service = UserService()
    profile_service = ProfileService()
    password_reset_service = PasswordResetService()
    password_reset_email_sender = send_password_reset_email


app = FastAPI(
    title="Nexova Authentication API",
    version="2.0.0",
    lifespan=lifespan,
)
app.include_router(inventory_router)
app.include_router(telemetry_router)
app.include_router(reporting_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.middleware("http")
async def timing_middleware(request: Request, call_next: Any) -> Response:
    """Log request duration for profiling and cache-opportunity detection."""
    import time
    import logging

    logger = logging.getLogger("api.timing")
    start = time.perf_counter()
    response = await call_next(request)
    duration = (time.perf_counter() - start) * 1000  # ms
    logger.info(
        f"{request.method} {request.url.path} → {response.status_code} | {duration:.1f}ms"
    )
    return response


@app.middleware("http")
async def add_cors_headers(request: Request, call_next: Any) -> Response:
    response = await call_next(request)
    request_origin = request.headers.get("Origin")
    if request_origin is None:
        response.headers["Access-Control-Allow-Origin"] = ALLOWED_ORIGIN
    else:
        normalized_origin = request_origin.rstrip("/")
        if normalized_origin in CORS_ALLOWED_ORIGINS:
            response.headers["Access-Control-Allow-Origin"] = normalized_origin
    response.headers["Access-Control-Allow-Methods"] = (
        "GET, POST, PUT, DELETE, OPTIONS"
    )
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return response


@app.options("/{path:path}")
async def cors_preflight(path: str) -> Response:
    del path
    return Response(status_code=204)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    del request
    errors = exc.errors()
    status = 400 if any(error.get("type") == "json_invalid" for error in errors) else 422
    return error_response(
        status,
        "Invalid JSON body",
        safe_validation_errors(errors),
    )


def _token_from_request(request: Request) -> str | None:
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return None
    token = authorization[len("Bearer ") :].strip()
    return token or None


def _check_auth(request: Request) -> tuple[str | None, JSONResponse | None]:
    token = _token_from_request(request)
    if token is None:
        return None, error_response(
            401,
            "Authentication required. Send a valid JWT Bearer token.",
        )
    user = get_current_user(token, UserHandler.user_service)
    if user is None:
        return None, error_response(
            401,
            "Authentication required. Send a valid JWT Bearer token.",
        )
    return str(user["id"]), None


@app.post(
    "/auth/login",
    response_model=LoginResponse,
    responses=API_ERROR_RESPONSES,
)
async def auth_login(body: LoginInput) -> Any:
    email = body.email
    password = body.password
    if not email or not password:
        return error_response(422, "Both email and password are required")

    user = UserHandler.user_service.authenticate(email, password)
    if user is None:
        return error_response(401, "Invalid email or password")
    return {
        "access_token": create_access_token(user["id"]),
        "token_type": "bearer",
        "user": {"id": user["id"], "role": user["role"]},
    }


@app.get("/auth/me", response_model=UserWithProfileResponse, responses=API_ERROR_RESPONSES)
async def auth_me(request: Request) -> Any:
    caller_id, auth_error = _check_auth(request)
    if auth_error is not None:
        return auth_error
    assert caller_id is not None

    user = UserHandler.user_service.get_user_response_by_id(caller_id)
    if user is None:
        return error_response(401, "Invalid authentication token")
    result = user.model_dump()
    profile = UserHandler.profile_service.get_profile_by_user_id(caller_id)
    result["profile"] = profile.model_dump() if profile else None
    return result


@app.post("/auth/forgot-password", response_model=MessageResponse, responses=API_ERROR_RESPONSES)
async def forgot_password(body: ForgotPasswordInput | None = None) -> Any:
    payload_email: str | None = (
        body.email.strip().lower() if body is not None and body.email else None
    )

    payload: ForgotPasswordRequest | None = None
    if payload_email:
        try:
            payload = ForgotPasswordRequest.model_validate({"email": payload_email})
        except ValidationError:
            payload = None

    user = (
        UserHandler.user_service.get_user_by_email(payload.email)
        if payload is not None
        else None
    )
    if payload is not None and user is not None and user["is_active"]:
        try:
            reset_token = UserHandler.password_reset_service.create_token(user["id"])
            reset_base_url = os.environ.get(
                "PASSWORD_RESET_URL",
                "http://localhost:3000/reset-password",
            ).rstrip("?")
            separator = "&" if "?" in reset_base_url else "?"
            reset_link = f"{reset_base_url}{separator}token={reset_token}"
            UserHandler.password_reset_email_sender(payload.email, reset_link)
        except (RuntimeError, OSError):
            pass

    return {"message": "If an account exists for this email, a reset link has been sent."}


@app.post("/auth/reset-password", response_model=MessageResponse, responses=API_ERROR_RESPONSES)
async def reset_password(body: ResetPasswordInput) -> Any:
    payload = ResetPasswordRequest.model_validate(body.model_dump())

    def update_password(user_id: str) -> bool:
        updated = UserHandler.user_service.update_user(
            user_id,
            UserUpdate(password=payload.new_password),
        )
        return updated is not None

    user_id = UserHandler.password_reset_service.consume_token_after_action(
        payload.token,
        update_password,
    )
    if user_id is None:
        return error_response(
            400,
            "Invalid, expired, or already used password reset token.",
        )
    return {"message": "Password updated successfully."}


@app.post("/auth/change-password", response_model=MessageResponse, responses=API_ERROR_RESPONSES)
async def change_password(
    request: Request,
    body: ChangePasswordInput,
) -> Any:
    caller_id, auth_error = _check_auth(request)
    if auth_error is not None:
        return auth_error
    assert caller_id is not None
    payload = ChangePasswordRequest.model_validate(body.model_dump())

    user = UserHandler.user_service.get_user_by_id(caller_id)
    if user is None:
        return error_response(401, "Invalid authentication token")
    if not UserHandler.user_service.authenticate(
        user["email"],
        payload.current_password,
    ):
        return error_response(400, "Current password is incorrect.")

    updated = UserHandler.user_service.update_user(
        caller_id,
        UserUpdate(password=payload.new_password),
    )
    if updated is None:
        return error_response(401, "Invalid authentication token")
    return {"message": "Password changed successfully."}


@app.post("/users", response_model=RegistrationResponse, status_code=201, responses=API_ERROR_RESPONSES)
async def create_user(body: RegisterInput) -> Any:
    values = body.model_dump(exclude={"name", "phone", "address"})
    profile_fields = body.model_dump(include={"name", "phone", "address"})
    try:
        payload = UserCreate.model_validate(values)
    except ValidationError as exc:
        return error_response(
            422,
            "Validation error",
            safe_validation_errors(exc.errors(include_url=False)),
        )
    try:
        profile_payload = ProfileCreate.model_validate(profile_fields)
    except ValidationError as exc:
        return error_response(
            422,
            "Validation error in profile fields",
            safe_validation_errors(exc.errors(include_url=False)),
        )

    try:
        user_response = UserHandler.user_service.create_user(payload)
    except ValueError as exc:
        return error_response(409, str(exc))

    profile_response = UserHandler.profile_service.create_profile(
        user_response.id,
        profile_payload,
    )
    return {"user": user_response.model_dump(), "profile": profile_response.model_dump()}


@app.get("/users", response_model=list[UserListItemResponse], responses=API_ERROR_RESPONSES)
async def list_users(request: Request) -> Any:
    caller_id, auth_error = _check_auth(request)
    if auth_error is not None:
        return auth_error
    assert caller_id is not None

    result = []
    for user in UserHandler.user_service.list_users():
        profile = UserHandler.profile_service.get_profile_by_user_id(user.id)
        result.append(
            {
                "id": user.id,
                "email": user.email,
                "is_active": user.is_active,
                "role": user.role,
                "profile": (
                    {
                        "name": profile.name,
                        "phone": profile.phone,
                    }
                    if profile
                    else None
                ),
            }
        )
    return result


@app.get("/users/{user_id}", response_model=UserWithProfileResponse, responses=API_ERROR_RESPONSES)
async def get_user(user_id: str, request: Request) -> Any:
    _, auth_error = _check_auth(request)
    if auth_error is not None:
        return auth_error
    user = UserHandler.user_service.get_user_response_by_id(user_id)
    if user is None:
        return error_response(404, f"User '{user_id}' not found")
    result = user.model_dump()
    profile = UserHandler.profile_service.get_profile_by_user_id(user_id)
    result["profile"] = profile.model_dump() if profile else None
    return result


@app.put("/users/{user_id}", response_model=UserWithProfileResponse, responses=API_ERROR_RESPONSES)
async def update_user(
    user_id: str,
    request: Request,
    body: UserUpdateInput,
) -> Any:
    auth_id, auth_error = _check_auth(request)
    if auth_error is not None:
        return auth_error
    assert auth_id is not None

    caller = UserHandler.user_service.get_user_by_id(auth_id)
    if caller is None:
        return error_response(401, "Invalid authentication token")
    target = UserHandler.user_service.get_user_by_id(user_id)
    if target is None:
        return error_response(404, f"User '{user_id}' not found")

    is_admin = caller["role"] == "admin"
    is_self = auth_id == user_id
    if not is_self and not is_admin:
        return error_response(
            403,
            "Forbidden. Only the user or an admin can update this account.",
        )
    body_data = body.model_dump(exclude_unset=True)
    if not is_admin and "role" in body_data:
        return error_response(403, "Forbidden. Only an admin can change the role.")

    try:
        payload = UserUpdate.model_validate(body_data)
    except ValidationError as exc:
        return error_response(
            422,
            "Validation error",
            safe_validation_errors(exc.errors(include_url=False)),
        )
    try:
        updated = UserHandler.user_service.update_user(user_id, payload)
    except ValueError as exc:
        return error_response(409, str(exc))
    if updated is None:
        return error_response(404, f"User '{user_id}' not found")

    result = updated.model_dump()
    profile = UserHandler.profile_service.get_profile_by_user_id(user_id)
    result["profile"] = profile.model_dump() if profile else None
    return result


@app.delete("/users/{user_id}", response_model=DeleteResponse, responses=API_ERROR_RESPONSES)
async def delete_user(user_id: str, request: Request) -> JSONResponse:
    auth_id, auth_error = _check_auth(request)
    if auth_error is not None:
        return auth_error
    assert auth_id is not None

    caller = UserHandler.user_service.get_user_by_id(auth_id)
    if caller is None:
        return error_response(401, "Invalid authentication token")
    target = UserHandler.user_service.get_user_by_id(user_id)
    if target is None:
        return error_response(404, f"User '{user_id}' not found")

    is_admin = caller["role"] == "admin"
    is_self = auth_id == user_id
    if not is_self and not is_admin:
        return error_response(
            403,
            "Forbidden. Only the user or an admin can delete this account.",
        )
    UserHandler.profile_service.delete_profile_by_user_id(user_id)
    deleted = UserHandler.user_service.delete_user(user_id)
    if not deleted:
        return error_response(404, f"User '{user_id}' not found")
    return {"deleted": user_id}


@app.get("/profiles/me", response_model=ProfileResponse, responses=API_ERROR_RESPONSES)
async def get_my_profile(request: Request) -> Any:
    caller_id, auth_error = _check_auth(request)
    if auth_error is not None:
        return auth_error
    assert caller_id is not None
    profile = UserHandler.profile_service.get_profile_by_user_id(caller_id)
    if profile is None:
        return error_response(404, "Profile not found")
    return profile.model_dump()


@app.put("/profiles/me", response_model=ProfileResponse, responses=API_ERROR_RESPONSES)
async def update_my_profile(
    request: Request,
    body: ProfileUpdateInput,
) -> Any:
    caller_id, auth_error = _check_auth(request)
    if auth_error is not None:
        return auth_error
    assert caller_id is not None
    if UserHandler.profile_service.get_profile_by_user_id(caller_id) is None:
        return error_response(404, "Profile not found")
    try:
        payload = ProfileUpdate.model_validate(body.model_dump(exclude_unset=True))
    except ValidationError as exc:
        return error_response(
            422,
            "Validation error",
            safe_validation_errors(exc.errors(include_url=False)),
        )
    updated = UserHandler.profile_service.update_profile(caller_id, payload)
    if updated is None:
        return error_response(500, "Failed to update profile")
    return updated.model_dump()


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    del request, exc
    return error_response(
        500,
        "An unexpected error occurred. Please try again later.",
    )


@app.api_route(
    "/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    include_in_schema=False,
)
async def unknown_route(path: str) -> JSONResponse:
    del path
    return error_response(404, "Not found")


class _UvicornServer:
    def __init__(self, host: str, port: int) -> None:
        config = uvicorn.Config(app, host=host, port=port, log_level="warning")
        self._server = uvicorn.Server(config)
        self._thread: threading.Thread | None = None

    def serve_forever(self) -> None:
        self._server.run()

    def shutdown(self) -> None:
        self._server.should_exit = True

    def server_close(self) -> None:
        if self._thread is not None:
            self._thread.join(timeout=5)


def run_server(host: str = HOST, port: int = PORT) -> _UvicornServer:
    return _UvicornServer(host, port)


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT)
