"""Utilitaires d'import JSON idempotent pour les référentiels (postes, agents)."""
import re
import unicodedata
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.poste import Poste
from app.models.service import Service
from app.models.user import TypeAgent, User, UserRole, UserStatut

_POSTE_STOP_WORDS = frozenset(
    {"DE", "DU", "DES", "LA", "LE", "LES", "D", "L", "A", "AU", "AUX", "ET", "EN"}
)
_MAX_POSTE_CODE_LEN = 20


def generate_poste_code(nom: str, existing_codes: set[str]) -> str:
    """Génère un code poste ASCII majuscule unique (≤ 20 caractères) à partir du nom."""
    normalized = (
        unicodedata.normalize("NFKD", nom)
        .encode("ascii", "ignore")
        .decode("ascii")
        .upper()
    )
    raw_tokens = [tok for tok in re.split(r"[^A-Z0-9]+", normalized) if tok]
    filtered_tokens = [tok for tok in raw_tokens if tok not in _POSTE_STOP_WORDS]
    tokens = filtered_tokens or raw_tokens or ["POSTE"]
    base = "_".join(tokens)[:_MAX_POSTE_CODE_LEN].rstrip("_") or "POSTE"

    if base not in existing_codes:
        return base

    index = 2
    while True:
        suffix = f"_{index}"
        prefix = base[: _MAX_POSTE_CODE_LEN - len(suffix)].rstrip("_") or "P"
        candidate = f"{prefix}{suffix}"
        if candidate not in existing_codes:
            return candidate
        index += 1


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
    existing_codes = {p.code.strip().upper() for p in existing_postes}

    created = 0
    skipped = 0
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Chaque entrée de 'postes' doit être un objet")
        raw_nom = entry.get("nom")
        if raw_nom is None or not str(raw_nom).strip():
            raise ValueError("Le nom d'un poste ne peut pas être vide")
        nom = str(raw_nom).strip()

        raw_code = entry.get("code")
        code = (
            str(raw_code).strip().upper()
            if raw_code is not None and str(raw_code).strip()
            else None
        )

        if nom.lower() in existing_noms or (
            code is not None and code in existing_codes
        ):
            skipped += 1
            continue

        if code is None:
            code = generate_poste_code(nom, existing_codes)
        elif len(code) > _MAX_POSTE_CODE_LEN:
            raise ValueError(
                f"Le code poste '{code}' dépasse {_MAX_POSTE_CODE_LEN} caractères"
            )

        raw_desc = entry.get("description")
        description = str(raw_desc).strip() or None if raw_desc is not None else None
        date_cloture = _parse_optional_iso_date(entry.get("date_cloture"))

        session.add(
            Poste(
                code=code,
                nom=nom,
                description=description,
                date_cloture=date_cloture,
            )
        )
        existing_noms.add(nom.lower())
        existing_codes.add(code)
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
