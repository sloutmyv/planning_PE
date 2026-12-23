"""Endpoints d'administration (tableau de bord, statut de configuration et supervision)."""
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.plan_roulement import PlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.poste import Poste
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User
from app.routers.admin_affectations import router as admin_affectations_router
from app.routers.admin_agents import router as admin_agents_router
from app.routers.admin_base_vie import router as admin_base_vie_router
from app.routers.admin_departements import router as admin_departements_router
from app.routers.admin_equipes import router as admin_equipes_router
from app.routers.admin_jours_feries import router as admin_jours_feries_router
from app.routers.admin_plans_journalier import router as admin_plans_journalier_router
from app.routers.admin_plans_roulement import router as admin_plans_roulement_router
from app.routers.admin_postes import router as admin_postes_router
from app.routers.admin_services import router as admin_services_router
from app.routers.admin_transport import router as admin_transport_router
from app.routers.admin_types_horaire import router as admin_types_horaire_router
from app.schemas.admin import (
    AdminDashboardCounts,
    AdminDashboardOut,
    SetupStatusOut,
)
from app.schemas.auth import UserAuthOut

router = APIRouter(tags=["admin"], dependencies=[Depends(require_admin)])
router.include_router(admin_services_router)
router.include_router(admin_departements_router)
router.include_router(admin_equipes_router)
router.include_router(admin_postes_router)
router.include_router(admin_agents_router)
router.include_router(admin_affectations_router)
router.include_router(admin_types_horaire_router)
router.include_router(admin_plans_journalier_router)
router.include_router(admin_plans_roulement_router)
router.include_router(admin_jours_feries_router)
router.include_router(admin_transport_router)
router.include_router(admin_base_vie_router)

_DASHBOARD_MODELS: tuple[tuple[str, type[Any]], ...] = (
    ("services", Service),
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


@router.get("/setup-status", response_model=SetupStatusOut)
async def get_setup_status(
    db: AsyncSession = Depends(get_db),
) -> SetupStatusOut:
    """Retourne l'état d'avancement du paramétrage des référentiels."""
    services = int((await db.execute(select(func.count(Service.id)))).scalar_one())
    departements = int(
        (await db.execute(select(func.count(Departement.id)))).scalar_one()
    )
    equipes = int((await db.execute(select(func.count(Team.id)))).scalar_one())
    postes = int((await db.execute(select(func.count(Poste.id)))).scalar_one())
    equipe_postes = int(
        (await db.execute(select(func.count(EquipePoste.id)))).scalar_one()
    )
    agents = int((await db.execute(select(func.count(User.id)))).scalar_one())
    affectations_agent_poste = int(
        (
            await db.execute(select(func.count(AffectationAgentPoste.id)))
        ).scalar_one()
    )
    types_horaire = int(
        (await db.execute(select(func.count(ShiftType.id)))).scalar_one()
    )
    types_horaire_roulement = int(
        (
            await db.execute(
                select(func.count(ShiftType.id)).where(
                    ShiftType.utilisable_dans_roulement.is_(True)
                )
            )
        ).scalar_one()
    )
    plans_journalier = int(
        (
            await db.execute(select(func.count(PlanRoulementJournalier.id)))
        ).scalar_one()
    )
    plans_journalier_roulement = int(
        (
            await db.execute(
                select(func.count(PlanRoulementJournalier.id))
                .join(
                    ShiftType,
                    PlanRoulementJournalier.type_horaire_id == ShiftType.id,
                )
                .where(ShiftType.utilisable_dans_roulement.is_(True))
            )
        ).scalar_one()
    )
    plans_roulement = int(
        (await db.execute(select(func.count(PlanRoulement.id)))).scalar_one()
    )

    return SetupStatusOut(
        services=services,
        departements=departements,
        equipes=equipes,
        postes=postes,
        equipe_postes=equipe_postes,
        agents=agents,
        affectations_agent_poste=affectations_agent_poste,
        types_horaire=types_horaire,
        types_horaire_roulement=types_horaire_roulement,
        plans_journalier=plans_journalier,
        plans_journalier_roulement=plans_journalier_roulement,
        plans_roulement=plans_roulement,
    )
