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
from app.routers.admin_agents import router as admin_agents_router
from app.routers.admin_departements import router as admin_departements_router
from app.routers.admin_equipes import router as admin_equipes_router
from app.routers.admin_plans_journalier import router as admin_plans_journalier_router
from app.routers.admin_plans_roulement import router as admin_plans_roulement_router
from app.routers.admin_postes import router as admin_postes_router
from app.routers.admin_sites import router as admin_sites_router
from app.routers.admin_types_horaire import router as admin_types_horaire_router
from app.schemas.admin import AdminDashboardCounts, AdminDashboardOut
from app.schemas.auth import UserAuthOut

router = APIRouter(tags=["admin"], dependencies=[Depends(require_admin)])
router.include_router(admin_sites_router)
router.include_router(admin_departements_router)
router.include_router(admin_equipes_router)
router.include_router(admin_postes_router)
router.include_router(admin_agents_router)
router.include_router(admin_types_horaire_router)
router.include_router(admin_plans_journalier_router)
router.include_router(admin_plans_roulement_router)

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
