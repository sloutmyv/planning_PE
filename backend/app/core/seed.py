"""Seed idempotent des référentiels par défaut (types d'horaire et jours fériés NC)."""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.shift_type import ShiftType
from app.models.user import TypeAgent, User, UserRole, UserStatut

VACANT_AGENT_MATRICULE = "POSTE_VACANT"

DEFAULT_SHIFT_TYPES: list[tuple[str, str, str, bool, str]] = [
    ("JT", "Jour travaillé", "#3B82F6", True, "travail"),
    ("JTC", "Jour travaillé conduite", "#2563EB", True, "travail"),
    ("JTT", "Jour travaillé télétravail", "#60A5FA", True, "travail"),
    ("NUIT", "Nuit travail conduite", "#1E40AF", True, "travail"),
    ("J43", "Travail 43 journée", "#1D4ED8", True, "travail"),
    ("AS_SITE", "Astreinte sur site", "#F59E0B", True, "astreinte"),
    ("AS_DOM", "Astreinte à domicile", "#FBBF24", True, "astreinte"),
    ("REPOS", "Repos", "#6B7280", True, "repos"),
    ("FERIE", "Jour férié", "#9CA3AF", False, "repos"),
    ("CP", "Congés payés", "#10B981", False, "repos"),
    ("CP_PREV", "Congés payés prévisionnel", "#34D399", False, "repos"),
    ("RC", "Repos compensateur", "#059669", False, "repos"),
    ("JF", "Journée flottante", "#6EE7B7", False, "repos"),
    ("CS", "Congés spéciaux", "#A7F3D0", False, "repos"),
    ("NUIT_SUP", "Nuit supplémentaire", "#D1D5DB", False, "repos"),
    ("MALADIE", "Maladie", "#EF4444", False, "repos"),
    ("ABS_INJ", "Absence injustifiée", "#DC2626", False, "repos"),
    ("DELEG", "Délégation du personnel", "#F87171", False, "travail"),
    ("CE", "Comité d'entreprise", "#FCA5A5", False, "travail"),
    ("CHSCT", "Comité hygiène sécurité", "#FECACA", False, "travail"),
    ("FORM_SITE", "Formation sur site", "#8B5CF6", False, "travail"),
    ("FORM_EXT", "Formation à l'extérieur", "#A78BFA", False, "travail"),
    ("JIM", "Journée information mission", "#C4B5FD", False, "travail"),
    ("MISS_EXT", "Mission à l'extérieur", "#DDD6FE", False, "travail"),
    ("RQC", "Remplacement De Quart chimie", "#EDE9FE", False, "travail"),
    ("GREVE", "Grève", "#F3F4F6", False, "repos"),
    ("HS", "Heure supplémentaire", "#F97316", False, "travail"),
    ("VACANT", "Poste vacant", "#E5E7EB", False, "repos"),
]


async def seed_default_shift_types(session: AsyncSession) -> int:
    """Insère les types d'horaire par défaut absents de la base.

    Retourne le nombre de types effectivement créés.
    """
    existing_codes = set((await session.execute(select(ShiftType.code))).scalars().all())
    to_create = [
        ShiftType(
            code=code,
            nom=nom,
            couleur=couleur,
            utilisable_dans_roulement=utilisable,
            categorie=categorie,
            est_heure_repos=(categorie == "repos"),
        )
        for code, nom, couleur, utilisable, categorie in DEFAULT_SHIFT_TYPES
        if code not in existing_codes
    ]
    if not to_create:
        return 0

    session.add_all(to_create)
    await session.commit()
    return len(to_create)


async def seed_vacant_agent(session: AsyncSession) -> User:
    """Crée de manière idempotente l'agent système spécial « Poste Vacant »."""
    existing = (
        await session.execute(
            select(User).where(User.matricule == VACANT_AGENT_MATRICULE)
        )
    ).scalar_one_or_none()
    if existing is not None:
        if not existing.is_vacant_placeholder:
            existing.is_vacant_placeholder = True
            await session.commit()
            await session.refresh(existing)
        return existing

    user = User(
        matricule=VACANT_AGENT_MATRICULE,
        nom="Vacant",
        prenom="Poste",
        role=UserRole.agent,
        statut=UserStatut.executant,
        type_agent=TypeAgent.enercal,
        is_local_account=False,
        is_active=True,
        is_vacant_placeholder=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


NC_FIXED_JOURS_FERIES: list[tuple[str, int, int]] = [
    ("Jour de l'An", 1, 1),
    ("Fête du Travail", 1, 5),
    ("Victoire 1945", 8, 5),
    ("Fête nationale", 14, 7),
    ("Assomption", 15, 8),
    ("Fête de la Citoyenneté", 24, 9),
    ("Toussaint", 1, 11),
    ("Armistice 1918", 11, 11),
    ("Noël", 25, 12),
]


def easter_sunday(year: int) -> date:
    """Calcule la date du dimanche de Pâques (algorithme grégorien anonyme)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def nc_movable_jours_feries(year: int) -> list[tuple[str, date]]:
    """Retourne les jours fériés mobiles de Nouvelle-Calédonie pour une année donnée."""
    easter = easter_sunday(year)
    return [
        ("Lundi de Pâques", easter + timedelta(days=1)),
        ("Jeudi de l'Ascension", easter + timedelta(days=39)),
        ("Lundi de Pentecôte", easter + timedelta(days=50)),
    ]


async def seed_nc_jours_feries(
    session: AsyncSession,
    start_year: int = 2026,
    end_year: int = 2030,
) -> dict[str, int]:
    """Insère de manière idempotente les jours fériés globaux de Nouvelle-Calédonie."""
    if end_year < start_year:
        raise ValueError(
            "L'année de fin doit être supérieure ou égale à l'année de début"
        )

    existing_rows = (
        await session.execute(
            select(
                JourFerie.type, JourFerie.jour, JourFerie.mois, JourFerie.date
            ).where(JourFerie.service_id.is_(None))
        )
    ).all()

    existing_fixed: set[tuple[int, int]] = set()
    existing_specific: set[date] = set()
    for jf_type, jour, mois, jf_date in existing_rows:
        if (
            jf_type == TypeJourFerie.date_annuel
            and jour is not None
            and mois is not None
        ):
            existing_fixed.add((jour, mois))
        elif jf_type == TypeJourFerie.chome_specifique and jf_date is not None:
            existing_specific.add(jf_date)

    to_create: list[JourFerie] = []
    fixed_created = 0
    for nom, jour, mois in NC_FIXED_JOURS_FERIES:
        if (jour, mois) not in existing_fixed:
            existing_fixed.add((jour, mois))
            to_create.append(
                JourFerie(
                    nom=nom,
                    jour=jour,
                    mois=mois,
                    date=None,
                    type=TypeJourFerie.date_annuel,
                    service_id=None,
                )
            )
            fixed_created += 1

    specific_created = 0
    for year in range(start_year, end_year + 1):
        for nom, jf_date in nc_movable_jours_feries(year):
            if jf_date not in existing_specific:
                existing_specific.add(jf_date)
                to_create.append(
                    JourFerie(
                        nom=nom,
                        jour=None,
                        mois=None,
                        date=jf_date,
                        type=TypeJourFerie.chome_specifique,
                        service_id=None,
                    )
                )
                specific_created += 1

    if to_create:
        session.add_all(to_create)
        await session.commit()

    return {
        "fixed_created": fixed_created,
        "specific_created": specific_created,
        "total_created": fixed_created + specific_created,
    }
