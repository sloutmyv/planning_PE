"""Tests unitaires et d'intégration pour l'import JSON idempotent et la CLI (Bloc 2.7)."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import main
from app.core.importer import (
    generate_poste_code,
    import_agents_from_data,
    import_postes_from_data,
)
from app.models.poste import Poste
from app.models.service import Service
from app.models.user import TypeAgent, User, UserRole, UserStatut

_DOCS_POSTES_PATH = (
    Path(__file__).resolve().parents[2] / "docs" / "postes.json"
)


def _sample_33_postes() -> dict:
    if _DOCS_POSTES_PATH.is_file():
        return json.loads(_DOCS_POSTES_PATH.read_text(encoding="utf-8"))
    return {
        "postes": [
            {"nom": f"Poste numéro {i} de la centrale", "description": None}
            for i in range(1, 34)
        ]
    }


def test_generate_poste_code_normalization_and_collision() -> None:
    existing: set[str] = set()
    c1 = generate_poste_code("Agent de Maîtrise EIA", existing)
    assert c1 == "AGENT_MAITRISE_EIA"
    assert len(c1) <= 20
    existing.add(c1)

    c2 = generate_poste_code("Chef de bloc/Rondier/Chimiste", existing)
    assert len(c2) <= 20
    assert "_" in c2
    existing.add(c2)

    # Collision -> suffixe _2, _3 en gardant ≤ 20 caractères
    dup1 = generate_poste_code("Chef de bloc/Rondier/Chimiste", existing)
    assert dup1.endswith("_2")
    assert len(dup1) <= 20
    existing.add(dup1)

    dup2 = generate_poste_code("Chef de bloc/Rondier/Chimiste", existing)
    assert dup2.endswith("_3")
    assert len(dup2) <= 20


async def test_import_postes_idempotent_33_postes(
    db_session: AsyncSession,
) -> None:
    data = _sample_33_postes()
    assert len(data["postes"]) == 33

    first = await import_postes_from_data(db_session, data)
    assert first == {"created": 33, "skipped": 0}

    postes = (await db_session.execute(select(Poste))).scalars().all()
    assert len(postes) == 33
    codes = [p.code for p in postes]
    assert len(set(codes)) == 33
    assert all(1 <= len(c) <= 20 for c in codes)

    # 2e appel strictement idempotent
    second = await import_postes_from_data(db_session, data)
    assert second == {"created": 0, "skipped": 33}


async def test_import_agents_idempotent_and_service_code(
    db_session: AsyncSession,
) -> None:
    service = Service(code="DON", nom="Doniambo")
    db_session.add(service)
    await db_session.commit()
    await db_session.refresh(service)

    data = {
        "agents": [
            {
                "matricule": "AG100",
                "nom": "Dupont",
                "prenom": "Jean",
                "statut": "maitrise",
                "date_depart": None,
            },
            {
                "matricule": "AG101",
                "nom": "Martin",
                "prenom": "Claire",
                "statut": "encadrant",
                "date_depart": "2026-06-30",
            },
        ]
    }

    with pytest.raises(ValueError, match="INCONNU"):
        await import_agents_from_data(db_session, data, service_code="INCONNU")

    first = await import_agents_from_data(db_session, data, service_code="DON")
    assert first == {"created": 2, "skipped": 0}

    users = (
        await db_session.execute(select(User).order_by(User.matricule))
    ).scalars().all()
    assert len(users) == 2
    assert users[0].role == UserRole.agent
    assert users[0].type_agent == TypeAgent.enercal
    assert users[0].statut == UserStatut.maitrise
    assert users[0].service_id == service.id
    assert users[1].statut == UserStatut.encadrant
    assert users[1].date_depart is not None

    # 2e appel idempotent
    second = await import_agents_from_data(db_session, data, service_code="DON")
    assert second == {"created": 0, "skipped": 2}


def test_cli_import_postes_and_agents_subcommands(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    postes_file = tmp_path / "postes.json"
    postes_file.write_text(
        json.dumps({"postes": [{"nom": "Rondier"}]}),
        encoding="utf-8",
    )
    with patch("app.cli.asyncio.run", return_value={"created": 1, "skipped": 0}):
        rc1 = main(["import-postes", str(postes_file)])
    assert rc1 == 0
    assert "1 créé(s)" in capsys.readouterr().out

    agents_file = tmp_path / "agents.json"
    agents_file.write_text(
        json.dumps(
            {
                "agents": [
                    {
                        "matricule": "M1",
                        "nom": "Test",
                        "prenom": "User",
                        "statut": "executant",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    with patch("app.cli.asyncio.run", return_value={"created": 1, "skipped": 0}):
        rc2 = main(["import-agents", str(agents_file), "--service-code", "DON"])
    assert rc2 == 0
    assert "1 créé(s)" in capsys.readouterr().out
