"""Endpoints API de suivi et compteurs d'heures (/api/v1/suivi)."""
import calendar
import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_suivi_access
from app.models.user import User
from app.schemas.suivi import SuiviHeuresOut
from app.services.suivi_heures import compute_suivi_heures

router = APIRouter(tags=["suivi"])


@router.get("/heures", response_model=SuiviHeuresOut)
async def get_suivi_heures(
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None),
    service_id: int | None = Query(None),
    departement_id: int | None = Query(None),
    equipe_id: int | None = Query(None),
    user_id: int | None = Query(None),
    user_ids: list[int] | None = Query(None),
    type_horaire_id: int | None = Query(None),
    categorie: Literal["travail", "repos", "astreinte"] | None = Query(None),
    current_user: User = Depends(require_suivi_access),
    db: AsyncSession = Depends(get_db),
) -> SuiviHeuresOut:
    """Retourne les compteurs d'heures travaillées, de repos et d'astreinte."""
    today = datetime.date.today()
    resolved_start = start_date if start_date is not None else today.replace(day=1)
    if end_date is not None:
        resolved_end = end_date
    else:
        last_day = calendar.monthrange(today.year, today.month)[1]
        resolved_end = datetime.date(today.year, today.month, last_day)

    result = await compute_suivi_heures(
        db=db,
        current_user=current_user,
        start_date=resolved_start,
        end_date=resolved_end,
        service_id=service_id,
        departement_id=departement_id,
        equipe_id=equipe_id,
        user_id=user_id,
        user_ids=user_ids,
        type_horaire_id=type_horaire_id,
        categorie=categorie,
    )
    return SuiviHeuresOut(**result)
