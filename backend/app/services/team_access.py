"""Helpers RBAC centralisés pour les droits d'un manager sur ses équipes."""
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models.team import Team, TeamManager
from app.models.user import User


def manager_team_condition(user: User) -> ColumnElement[bool]:
    """Condition SQLAlchemy désignant les équipes gérées par l'utilisateur."""
    conds: list[ColumnElement[bool]] = [
        Team.manager_id == user.id,
        Team.id.in_(
            select(TeamManager.team_id).where(TeamManager.user_id == user.id)
        ),
    ]
    if user.equipe_id is not None:
        conds.append(Team.id == user.equipe_id)
    return or_(*conds)


async def get_managed_team_ids(db: AsyncSession, user: User) -> set[int]:
    """Retourne l'ensemble des identifiants d'équipes gérées par le manager."""
    rows = (
        await db.execute(select(Team.id).where(manager_team_condition(user)))
    ).scalars().all()
    return set(rows)


async def is_user_manager_of_team(
    db: AsyncSession, user: User, team: Team
) -> bool:
    """Indique si l'utilisateur gère l'équipe (rattachement, manager_id ou team_managers)."""
    if user.equipe_id == team.id or team.manager_id == user.id:
        return True
    exists = (
        await db.execute(
            select(TeamManager.id).where(
                TeamManager.team_id == team.id,
                TeamManager.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    return exists is not None
