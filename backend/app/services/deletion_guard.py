"""Service centralisé de verrouillage des suppressions avec détail des liaisons."""
from typing import Any

from app.core.exceptions import AppError

_MAX_ITEMS_PER_GROUP = 10


def build_link_group(
    link_type: str,
    label: str,
    rows: list[tuple[int, str]],
    total: int | None = None,
) -> dict[str, Any]:
    """Construit un groupe de liaisons actives (items plafonnés à 10, count exact)."""
    count = total if total is not None else len(rows)
    items = [
        {"id": row_id, "label": row_label}
        for row_id, row_label in rows[:_MAX_ITEMS_PER_GROUP]
    ]
    return {
        "type": link_type,
        "label": label,
        "count": count,
        "items": items,
    }


def raise_conflict_in_use(
    entity: str,
    entity_id: int,
    field: str,
    can_close: bool,
    links: list[dict[str, Any]],
    detail: str | None = None,
) -> None:
    """Lève AppError(409 CONFLICT_IN_USE) si au moins un groupe de liaisons est non vide."""
    non_empty_links = [link for link in links if link.get("count", 0) > 0]
    if not non_empty_links:
        return
    raise AppError(
        409,
        detail or "Suppression impossible : des enregistrements sont liés.",
        "CONFLICT_IN_USE",
        field=field,
        context={
            "entity": entity,
            "entity_id": entity_id,
            "can_close": can_close,
            "links": non_empty_links,
        },
    )
