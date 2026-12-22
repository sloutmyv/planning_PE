"""Utilitaires d'import JSON idempotent pour les référentiels (postes, agents)."""
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.poste import Poste
from app.models.service import Service
from app.models.user import TypeAgent, User, UserRole, UserStatut


def _parse_optional_iso_date(raw_value: Any) -> date | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, date):
        return raw_value
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        return date.fromisoformat(stripped) if stripped else None
    raise ValueError(f"Format de date invalide : {raw_value!r}")


async def import_postes_from_data(
    session: AsyncSession, data: dict[str, Any]
) -> dict[str, int]:
    """Importe une liste de postes depuis un dictionnaire JSON de façon idempotente."""
    entries = data.get("postes")
    if not isinstance(entries, list):
        raise ValueError("Le champ 'postes' doit être une liste")

    existing_postes = (await session.execute(select(Poste))).scalars().all()
    existing_noms = {p.nom.strip().lower() for p in existing_postes}

    created = 0
    skipped = 0
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Chaque entrée de 'postes' doit être un objet")
        raw_nom = entry.get("nom")
        if raw_nom is None or not str(raw_nom).strip():
            raise ValueError("Le nom d'un poste ne peut pas être vide")
        nom = str(raw_nom).strip()

        if nom.lower() in existing_noms:
            skipped += 1
            continue

        raw_desc = entry.get("description")
        description = str(raw_desc).strip() or None if raw_desc is not None else None

        session.add(
            Poste(
                nom=nom,
                description=description,
            )
        )
        existing_noms.add(nom.lower())
        created += 1

    await session.commit()
    return {"created": created, "skipped": skipped}


async def import_agents_from_data(
    session: AsyncSession,
    data: dict[str, Any],
    service_code: str | None = None,
) -> dict[str, int]:
    """Importe une liste d'agents depuis un dictionnaire JSON de façon idempotente."""
    entries = data.get("agents")
    if not isinstance(entries, list):
        raise ValueError("Le champ 'agents' doit être une liste")

    service_id: int | None = None
    if service_code is not None and service_code.strip():
        cleaned_service_code = service_code.strip()
        service_id = (
            await session.execute(
                select(Service.id).where(Service.code == cleaned_service_code)
            )
        ).scalar_one_or_none()
        if service_id is None:
            raise ValueError(
                f"Service introuvable pour le code '{cleaned_service_code}'"
            )

    existing_matricules = {
        m.strip()
        for m in (await session.execute(select(User.matricule))).scalars().all()
    }

    created = 0
    skipped = 0
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Chaque entrée de 'agents' doit être un objet")
        raw_matricule = entry.get("matricule")
        if raw_matricule is None or not str(raw_matricule).strip():
            raise ValueError("Le matricule d'un agent ne peut pas être vide")
        matricule = str(raw_matricule).strip()

        if matricule in existing_matricules:
            skipped += 1
            continue

        raw_nom = entry.get("nom")
        raw_prenom = entry.get("prenom")
        if raw_nom is None or not str(raw_nom).strip():
            raise ValueError(f"Le nom de l'agent '{matricule}' ne peut pas être vide")
        if raw_prenom is None or not str(raw_prenom).strip():
            raise ValueError(
                f"Le prénom de l'agent '{matricule}' ne peut pas être vide"
            )

        nom = str(raw_nom).strip()
        prenom = str(raw_prenom).strip()
        statut = UserStatut(entry["statut"])
        date_depart = _parse_optional_iso_date(entry.get("date_depart"))
        raw_email = entry.get("email")
        email = str(raw_email).strip() or None if raw_email is not None else None
        raw_tel = entry.get("telephone")
        telephone = str(raw_tel).strip() or None if raw_tel is not None else None

        session.add(
            User(
                matricule=matricule,
                nom=nom,
                prenom=prenom,
                email=email,
                telephone=telephone,
                role=UserRole.agent,
                type_agent=TypeAgent.enercal,
                statut=statut,
                date_depart=date_depart,
                service_id=service_id,
            )
        )
        existing_matricules.add(matricule)
        created += 1

    await session.commit()
    return {"created": created, "skipped": skipped}
