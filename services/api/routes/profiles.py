from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from auth import services
from auth.models import ProfileRead, ProfileUpdate
from auth.security import get_current_user

profiles_router = APIRouter(prefix="/profiles", tags=["profiles"])


@profiles_router.get("/me", response_model=ProfileRead)
def get_my_profile(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> ProfileRead:
    """Devuelve el perfil del usuario autenticado."""
    profile = services.get_profile_by_user_id(current_user["id"])
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Perfil no encontrado.",
        )
    return profile


@profiles_router.put("/me", response_model=ProfileRead)
def update_my_profile(
    data: ProfileUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> ProfileRead:
    """Actualiza el perfil del usuario autenticado."""
    profile = services.update_profile(current_user["id"], data)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Perfil no encontrado.",
        )
    return profile
