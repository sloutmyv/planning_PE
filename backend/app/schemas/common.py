"""Utilitaires et schémas Pydantic communs."""
import math
import re
from typing import Generic, TypeVar

from pydantic import BaseModel

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

T = TypeVar("T")


def normalize_optional_str(value: str | None) -> str | None:
    """Normalise une chaîne optionnelle : vide/espaces -> None, sinon strip()."""
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    return stripped or None


def validate_optional_hex_color(value: str | None) -> str | None:
    """Valide une couleur hexadécimale optionnelle (#RRGGBB) et la normalise en majuscules."""
    normalized = normalize_optional_str(value)
    if normalized is None:
        return None
    if not HEX_COLOR_RE.match(normalized):
        raise ValueError("Couleur hexadécimale invalide (format attendu : #RRGGBB)")
    return normalized.upper()


def validate_required_hex_color(value: str) -> str:
    """Valide une couleur hexadécimale obligatoire (#RRGGBB) et la normalise en majuscules."""
    if not isinstance(value, str):
        raise ValueError("Couleur hexadécimale invalide (format attendu : #RRGGBB)")
    stripped = value.strip()
    if not stripped or not HEX_COLOR_RE.match(stripped):
        raise ValueError("Couleur hexadécimale invalide (format attendu : #RRGGBB)")
    return stripped.upper()


class PaginatedResponse(BaseModel, Generic[T]):
    """Réponse paginée générique."""

    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


def build_paginated(
    items: list[T],
    total: int,
    page: int,
    page_size: int,
) -> PaginatedResponse[T]:
    """Construit une réponse paginée à partir des éléments et métadonnées."""
    pages = math.ceil(total / page_size) if total > 0 else 0
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )
