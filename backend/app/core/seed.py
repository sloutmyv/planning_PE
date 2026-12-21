"""Seed idempotent des types d'horaire par défaut (spec-fonctionnelle §3.8)."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.shift_type import ShiftType

DEFAULT_SHIFT_TYPES: list[tuple[str, str, str, bool]] = [
    ("JT", "Jour travaillé", "#3B82F6", True),
    ("JTC", "Jour travaillé conduite", "#2563EB", True),
    ("JTT", "Jour travaillé télétravail", "#60A5FA", True),
    ("NUIT", "Nuit travail conduite", "#1E40AF", True),
    ("J43", "Travail 43 journée", "#1D4ED8", True),
    ("AS_SITE", "Astreinte sur site", "#F59E0B", True),
    ("AS_DOM", "Astreinte à domicile", "#FBBF24", True),
    ("REPOS", "Repos", "#6B7280", True),
    ("FERIE", "Jour férié", "#9CA3AF", False),
    ("CP", "Congés payés", "#10B981", False),
    ("CP_PREV", "Congés payés prévisionnel", "#34D399", False),
    ("RC", "Repos compensateur", "#059669", False),
    ("JF", "Journée flottante", "#6EE7B7", False),
    ("CS", "Congés spéciaux", "#A7F3D0", False),
    ("NUIT_SUP", "Nuit supplémentaire", "#D1D5DB", False),
    ("MALADIE", "Maladie", "#EF4444", False),
    ("ABS_INJ", "Absence injustifiée", "#DC2626", False),
    ("DELEG", "Délégation du personnel", "#F87171", False),
    ("CE", "Comité d'entreprise", "#FCA5A5", False),
    ("CHSCT", "Comité hygiène sécurité", "#FECACA", False),
    ("FORM_SITE", "Formation sur site", "#8B5CF6", False),
    ("FORM_EXT", "Formation à l'extérieur", "#A78BFA", False),
    ("JIM", "Journée information mission", "#C4B5FD", False),
    ("MISS_EXT", "Mission à l'extérieur", "#DDD6FE", False),
    ("RQC", "Remplacement De Quart chimie", "#EDE9FE", False),
    ("GREVE", "Grève", "#F3F4F6", False),
    ("HS", "Heure supplémentaire", "#F97316", False),
    ("VACANT", "Poste vacant", "#E5E7EB", False),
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
        )
        for code, nom, couleur, utilisable in DEFAULT_SHIFT_TYPES
        if code not in existing_codes
    ]
    if not to_create:
        return 0

    session.add_all(to_create)
    await session.commit()
    return len(to_create)
