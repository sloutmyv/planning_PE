"""Tests unitaires et d'intégration des modèles SQLAlchemy de base (Bloc 1.1)."""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AccesPlanning,
    Departement,
    Poste,
    ShiftType,
    Site,
    Team,
    TypeAgent,
    User,
    UserRole,
    UserStatut,
)


async def test_create_and_read_all_base_models(db_session: AsyncSession) -> None:
    site = Site(
        code="PRON",
        nom="Prony Énergies",
        adresse="Route de Prony, Mont-Dore",
    )
    db_session.add(site)
    await db_session.flush()

    dept = Departement(
        code="EXP",
        nom="Exploitation",
        site_id=site.id,
        couleur="#1E88E5",
    )
    db_session.add(dept)
    await db_session.flush()

    team = Team(
        code="Q1",
        nom="Quart 1",
        description="Équipe de quart 1",
        departement_id=dept.id,
        couleur="#43A047",
        effectif_cible=6,
    )
    db_session.add(team)
    await db_session.flush()

    poste = Poste(
        code="CR",
        nom="Chef de Bloc",
        description="Responsable salle de commande",
        couleur="#FB8C00",
    )
    db_session.add(poste)

    user = User(
        matricule="M0001",
        nom="Dupont",
        prenom="Jean",
        email="jean.dupont@enercal.nc",
        role=UserRole.manager,
        statut=UserStatut.encadrant,
        type_agent=TypeAgent.enercal,
        manager=True,
        cadre=True,
        acces_planning=AccesPlanning.ecriture_equipe,
        site_id=site.id,
        departement_id=dept.id,
        equipe_id=team.id,
    )
    db_session.add(user)

    shift_type = ShiftType(
        code="M",
        nom="Matin",
        couleur="#FDD835",
        utilisable_dans_roulement=True,
    )
    db_session.add(shift_type)
    await db_session.commit()

    assert (await db_session.get(Site, site.id)).fuseau_horaire == "Pacific/Noumea"
    assert (await db_session.get(Departement, dept.id)).nom == "Exploitation"
    assert (await db_session.get(Team, team.id)).effectif_cible == 6
    assert (await db_session.get(Poste, poste.id)).code == "CR"
    loaded_user = await db_session.get(User, user.id)
    assert loaded_user is not None
    assert loaded_user.quotite == 100
    assert loaded_user.contrat_heures == 2100
    assert loaded_user.is_active is True
    assert loaded_user.is_local_account is False
    assert (await db_session.get(ShiftType, shift_type.id)).utilisable_dans_roulement is True


async def test_unique_site_code(db_session: AsyncSession) -> None:
    db_session.add(Site(code="S1", nom="Site 1"))
    await db_session.flush()

    db_session.add(Site(code="S1", nom="Site 1 bis"))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_unique_departement_site_code_and_cross_site_allowed(
    db_session: AsyncSession,
) -> None:
    s1 = Site(code="S1", nom="Site 1")
    s2 = Site(code="S2", nom="Site 2")
    db_session.add_all([s1, s2])
    await db_session.flush()

    # Même code autorisé sur deux sites différents
    d1 = Departement(code="EXP", nom="Exploitation S1", site_id=s1.id)
    d2 = Departement(code="EXP", nom="Exploitation S2", site_id=s2.id)
    db_session.add_all([d1, d2])
    await db_session.flush()

    # Doublon sur le même site refusé
    db_session.add(Departement(code="EXP", nom="Exploitation S1 dup", site_id=s1.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_unique_team_departement_code_and_cross_dept_allowed(
    db_session: AsyncSession,
) -> None:
    s = Site(code="S1", nom="Site 1")
    db_session.add(s)
    await db_session.flush()

    d1 = Departement(code="D1", nom="Dept 1", site_id=s.id)
    d2 = Departement(code="D2", nom="Dept 2", site_id=s.id)
    db_session.add_all([d1, d2])
    await db_session.flush()

    # Même code autorisé sur deux départements différents
    t1 = Team(code="Q1", nom="Quart 1 D1", departement_id=d1.id)
    t2 = Team(code="Q1", nom="Quart 1 D2", departement_id=d2.id)
    db_session.add_all([t1, t2])
    await db_session.flush()

    # Doublon dans le même département refusé
    db_session.add(Team(code="Q1", nom="Quart 1 D1 dup", departement_id=d1.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_unique_poste_code(db_session: AsyncSession) -> None:
    db_session.add(Poste(code="P1", nom="Poste 1"))
    await db_session.flush()

    db_session.add(Poste(code="P1", nom="Poste 1 dup"))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_unique_user_matricule_and_email(db_session: AsyncSession) -> None:
    db_session.add(
        User(matricule="M100", nom="A", prenom="A", email="a@enercal.nc")
    )
    await db_session.flush()

    db_session.add(
        User(matricule="M100", nom="B", prenom="B", email="b@enercal.nc")
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    db_session.add(
        User(matricule="M200", nom="A", prenom="A", email="dup@enercal.nc")
    )
    await db_session.flush()

    db_session.add(
        User(matricule="M201", nom="B", prenom="B", email="dup@enercal.nc")
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_unique_shift_type_code(db_session: AsyncSession) -> None:
    db_session.add(ShiftType(code="M", nom="Matin", couleur="#FFFFFF"))
    await db_session.flush()

    db_session.add(ShiftType(code="M", nom="Matin dup", couleur="#000000"))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_invalid_departement_site_fk(db_session: AsyncSession) -> None:
    db_session.add(Departement(code="ORPHAN", nom="Orphelin", site_id=999999))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.parametrize("quotite", [0, 101])
async def test_user_quotite_check_constraint(
    db_session: AsyncSession, quotite: int
) -> None:
    db_session.add(User(matricule=f"MQ{quotite}", nom="Q", prenom="T", quotite=quotite))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_user_contrat_heures_check_constraint(db_session: AsyncSession) -> None:
    db_session.add(User(matricule="MC0", nom="C", prenom="T", contrat_heures=0))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


def test_removed_legacy_attributes_absent() -> None:
    assert not hasattr(User, "n_chambre")
    assert not hasattr(User, "arret_navette")
    assert not hasattr(Poste, "equipe_id")


async def test_circular_team_manager_and_user_equipe(db_session: AsyncSession) -> None:
    site = Site(code="CIRC", nom="Site Circulaire")
    db_session.add(site)
    await db_session.flush()

    dept = Departement(code="EXP", nom="Exploitation", site_id=site.id)
    db_session.add(dept)
    await db_session.flush()

    team = Team(code="Q1", nom="Quart 1", departement_id=dept.id)
    db_session.add(team)
    await db_session.flush()

    manager = User(
        matricule="MGR1",
        nom="Chef",
        prenom="Equipe",
        role=UserRole.manager,
        manager=True,
        site_id=site.id,
        departement_id=dept.id,
        equipe_id=team.id,
    )
    db_session.add(manager)
    await db_session.flush()

    team.manager_id = manager.id
    await db_session.commit()

    res_team = (
        await db_session.execute(select(Team).where(Team.id == team.id))
    ).scalar_one()
    res_user = (
        await db_session.execute(select(User).where(User.id == manager.id))
    ).scalar_one()

    assert res_team.manager_id == res_user.id
    assert res_user.equipe_id == res_team.id
