"""CLI d'administration Planning PE (création/mise à jour du compte admin local)."""
import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.importer import import_agents_from_data, import_postes_from_data
from app.core.security import hash_password
from app.core.seed import seed_default_shift_types, seed_nc_jours_feries
from app.models.user import TypeAgent, User, UserRole, UserStatut

_MIN_PASSWORD_LENGTH = 8


def _validate_admin_inputs(matricule: str, password: str) -> str:
    cleaned_matricule = matricule.strip()
    if not cleaned_matricule:
        raise ValueError("Le matricule ne peut pas être vide")
    if len(password) < _MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Le mot de passe doit contenir au moins {_MIN_PASSWORD_LENGTH} caractères"
        )
    return cleaned_matricule


async def create_or_update_admin(
    session: AsyncSession,
    matricule: str,
    password: str,
    nom: str | None,
    prenom: str | None,
    email: str | None,
    update_password: bool,
) -> User:
    """Crée ou met à jour un compte administrateur local en base."""
    cleaned_matricule = _validate_admin_inputs(matricule, password)

    result = await session.execute(
        select(User).where(User.matricule == cleaned_matricule)
    )
    user = result.scalar_one_or_none()

    if user is not None:
        if not update_password:
            raise ValueError(
                f"Le matricule '{cleaned_matricule}' existe déjà "
                "(utilisez --update-password pour mettre à jour le compte)"
            )
        user.password_hash = hash_password(password)
        user.role = UserRole.admin
        user.is_local_account = True
        user.is_active = True
        user.date_depart = None
        if nom is not None and nom.strip():
            user.nom = nom.strip()
        if prenom is not None and prenom.strip():
            user.prenom = prenom.strip()
        if email is not None:
            user.email = email.strip() or None
    else:
        resolved_nom = nom.strip() if nom is not None and nom.strip() else "Admin"
        resolved_prenom = (
            prenom.strip() if prenom is not None and prenom.strip() else "Système"
        )
        resolved_email = email.strip() or None if email is not None else None
        user = User(
            matricule=cleaned_matricule,
            nom=resolved_nom,
            prenom=resolved_prenom,
            email=resolved_email,
            role=UserRole.admin,
            statut=UserStatut.encadrant,
            type_agent=TypeAgent.enercal,
            is_local_account=True,
            is_active=True,
            password_hash=hash_password(password),
        )
        session.add(user)

    await session.commit()
    await session.refresh(user)
    return user


async def _run_create_admin(args: argparse.Namespace) -> User:
    async with AsyncSessionLocal() as session:
        return await create_or_update_admin(
            session=session,
            matricule=args.matricule,
            password=args.password,
            nom=args.nom,
            prenom=args.prenom,
            email=args.email,
            update_password=args.update_password,
        )


async def _run_seed_shift_types() -> int:
    async with AsyncSessionLocal() as session:
        return await seed_default_shift_types(session)


async def _run_seed_jours_feries(start_year: int, end_year: int) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        return await seed_nc_jours_feries(
            session, start_year=start_year, end_year=end_year
        )


def _load_json_input(file_arg: str) -> dict[str, Any]:
    raw = sys.stdin.read() if file_arg == "-" else Path(file_arg).read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Le JSON racine doit être un objet")
    return data


async def _run_import_postes(data: dict[str, Any]) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        return await import_postes_from_data(session, data)


async def _run_import_agents(
    data: dict[str, Any], service_code: str | None
) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        return await import_agents_from_data(session, data, service_code=service_code)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="Outils CLI d'administration Planning PE",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_admin = subparsers.add_parser(
        "create-admin",
        help="Crée ou met à jour un compte administrateur local",
    )
    create_admin.add_argument("--matricule", required=True, help="Matricule de l'admin")
    create_admin.add_argument(
        "--password", required=True, help="Mot de passe (>= 8 caractères)"
    )
    create_admin.add_argument(
        "--nom", default=None, help="Nom de l'administrateur (défaut: Admin)"
    )
    create_admin.add_argument(
        "--prenom", default=None, help="Prénom de l'administrateur (défaut: Système)"
    )
    create_admin.add_argument(
        "--email",
        default=None,
        help="Email de l'administrateur (ex: admin@planning.local)",
    )
    create_admin.add_argument(
        "--update-password",
        action="store_true",
        help="Met à jour le mot de passe si le matricule existe déjà",
    )
    subparsers.add_parser(
        "seed-shift-types",
        help="Insère les 28 types d'horaire par défaut de manière idempotente",
    )
    seed_jf = subparsers.add_parser(
        "seed-jours-feries",
        help="Insère les jours fériés officiels de Nouvelle-Calédonie de manière idempotente",
    )
    seed_jf.add_argument(
        "--start-year",
        type=int,
        default=2026,
        help="Année de début pour les jours fériés mobiles (défaut: 2026)",
    )
    seed_jf.add_argument(
        "--end-year",
        type=int,
        default=2030,
        help="Année de fin pour les jours fériés mobiles (défaut: 2030)",
    )
    import_postes = subparsers.add_parser(
        "import-postes",
        help="Importe un référentiel de postes depuis un fichier JSON (ou '-' pour stdin)",
    )
    import_postes.add_argument("file", help="Chemin du fichier JSON ou '-' pour stdin")

    import_agents = subparsers.add_parser(
        "import-agents",
        help="Importe une liste d'agents depuis un fichier JSON (ou '-' pour stdin)",
    )
    import_agents.add_argument("file", help="Chemin du fichier JSON ou '-' pour stdin")
    import_agents.add_argument(
        "--service-code",
        default=None,
        help="Code du service auquel rattacher les agents importés",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée principal de la CLI."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        try:
            _validate_admin_inputs(args.matricule, args.password)
            user = asyncio.run(_run_create_admin(args))
        except ValueError as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            sys.exit(1)

        action = "mis à jour" if args.update_password else "créé"
        print(f"Administrateur '{user.matricule}' {action} avec succès.")
        return 0

    if args.command == "seed-shift-types":
        created = asyncio.run(_run_seed_shift_types())
        print(f"{created} type(s) d'horaire créé(s).")
        return 0

    if args.command == "seed-jours-feries":
        try:
            stats = asyncio.run(
                _run_seed_jours_feries(args.start_year, args.end_year)
            )
        except ValueError as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            sys.exit(1)
        print(
            f"Jours fériés NC créés : {stats['fixed_created']} fixe(s), "
            f"{stats['specific_created']} spécifique(s) ({stats['total_created']} au total)."
        )
        return 0

    if args.command == "import-postes":
        try:
            data = _load_json_input(args.file)
            stats = asyncio.run(_run_import_postes(data))
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            sys.exit(1)
        print(
            f"Postes importés : {stats['created']} créé(s), {stats['skipped']} ignoré(s)."
        )
        return 0

    if args.command == "import-agents":
        try:
            data = _load_json_input(args.file)
            stats = asyncio.run(_run_import_agents(data, args.service_code))
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            sys.exit(1)
        print(
            f"Agents importés : {stats['created']} créé(s), {stats['skipped']} ignoré(s)."
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
