from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class Role(str, Enum):
    """Roles permitidos para los usuarios de la plataforma."""

    admin = "admin"
    manager = "manager"
    user = "user"


class UserCreate(BaseModel):
    """Datos para crear un usuario y su perfil inicial."""

    email: str
    password: str = Field(min_length=8)
    name: str | None = None
    phone: str | None = None
    address: str | None = None


class UserUpdate(BaseModel):
    """Datos opcionales para actualizar un usuario."""

    email: str | None = None
    role: Role | None = None


class UserPublic(BaseModel):
    """Datos públicos de un usuario, sin email ni credenciales."""

    id: str
    role: Role = Role.user
    is_active: bool
    created_at: datetime


class UserListItem(BaseModel):
    """Datos de un usuario en el listado, sin email ni credenciales."""

    id: str
    role: Role = Role.user
    is_active: bool


class ProfileUpdate(BaseModel):
    """Datos opcionales para actualizar un perfil."""

    name: str | None = None
    phone: str | None = None
    address: str | None = None


class ProfileRead(BaseModel):
    """Datos del perfil asociado a un usuario."""

    name: str | None = None
    phone: str | None = None
    address: str | None = None


class LoginRequest(BaseModel):
    """Credenciales para iniciar sesión."""

    email: str
    password: str


class TokenResponse(BaseModel):
    """Token de acceso devuelto al iniciar sesión."""

    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    """Datos del usuario autenticado y su perfil, si existe."""

    id: str
    email: str
    role: Role = Role.user
    profile: ProfileRead | None = None


class ForgotPasswordRequest(BaseModel):
    """Email para solicitar el restablecimiento de contraseña."""

    email: str


class ResetPasswordRequest(BaseModel):
    """Token y nueva contraseña para restablecerla."""

    token: str
    new_password: str = Field(min_length=8)


class ChangePasswordRequest(BaseModel):
    """Contraseña actual y nueva para un usuario autenticado."""

    current_password: str
    new_password: str = Field(min_length=8)


class MessageResponse(BaseModel):
    """Mensaje genérico de respuesta."""

    message: str
