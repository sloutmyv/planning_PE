"""Endpoints d'administration (tableau de bord et supervision)."""
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.departement import Departement
from app.models.poste import Poste
from app.models.shift_type import ShiftType
from app.models.site import Site
from app.models.team import Team
from app.models.user import User
from app.schemas.admin import AdminDashboardCounts, AdminDashboardOut
from app.schemas.auth import UserAuthOut

router = APIRouter(tags=["admin"], dependencies=[Depends(require_admin)])

_DASHBOARD_MODELS: tuple[tuple[str, type[Any]], ...] = (
    ("sites", Site),
    ("departements", Departement),
    ("teams", Team),
    ("postes", Poste),
    ("users", User),
    ("shift_types", ShiftType),
)


@router.get("/dashboard", response_model=AdminDashboardOut)
async def get_dashboard(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> AdminDashboardOut:
    """Retourne les compteurs des référentiels et le profil de l'administrateur."""
    counts_data: dict[str, int] = {}
    for key, model in _DASHBOARD_MODELS:
        result = await db.execute(select(func.count(model.id)))
        counts_data[key] = int(result.scalar_one())

    return AdminDashboardOut(
        counts=AdminDashboardCounts(**counts_data),
        admin=UserAuthOut.model_validate(current_user),
    )
