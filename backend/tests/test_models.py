"""Tests unitaires et d'intégration des modèles SQLAlchemy (Étape B)."""
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ROLE_TO_ACCES_PLANNING,
    AccesPlanning,
    AffectationAgentPoste,
    AffectationPlanPoste,
    Departement,
    EquipePoste,
    EquipePosteJourFerie,
    JourFerie,
    PlanRoulement,
    Poste,
    Service,
    ShiftType,
    Team,
    TypeAgent,
    TypeJourFerie,
    User,
    UserRole,
    UserStatut,
)


async def test_create_and_read_all_base_models(db_session: AsyncSession) -> None:
    service = Service(
        code="PRON",
        nom="Prony Énergies",
        adresse="Route de Prony, Mont-Dore",
    )
    db_session.add(service)
    await db_session.flush()

    dept = Departement(
        code="EXP",
        nom="Exploitation",
        service_id=service.id,
        ordre=5,
    )
    db_session.add(dept)
    await db_session.flush()

    team = Team(
        nom="Quart 1",
        description="Équipe de quart 1",
        departement_id=dept.id,
        couleur="#43A047",
        ordre=1,
        effectif_cible=6,
    )
    db_session.add(team)
    await db_session.flush()

    poste = Poste(
        nom="Chef de Bloc",
        description="Responsable salle de commande",
    )
    db_session.add(poste)
    await db_session.flush()

    user = User(
        matricule="M0001",
        nom="Dupont",
        prenom="Jean",
        email="jean.dupont@enercal.nc",
        role=UserRole.manager,
        statut=UserStatut.encadrant,
        type_agent=TypeAgent.enercal,
        service_id=service.id,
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
    await db_session.flush()

    ep = EquipePoste(equipe_id=team.id, poste_id=poste.id)
    db_session.add(ep)
    await db_session.flush()
    aff = AffectationAgentPoste(
        user_id=user.id,
        equipe_poste_id=ep.id,
        poste_id=poste.id,
        equipe_id=team.id,
        date_debut=date(2026, 1, 1),
        date_fin=date(2026, 12, 31),
    )
    db_session.add(aff)
    await db_session.commit()

    assert (await db_session.get(Service, service.id)).fuseau_horaire == "Pacific/Noumea"
    loaded_dept = await db_session.get(Departement, dept.id)
    assert loaded_dept is not None
    assert loaded_dept.nom == "Exploitation"
    assert loaded_dept.ordre == 5
    loaded_team = await db_session.get(Team, team.id)
    assert loaded_team is not None
    assert loaded_team.effectif_cible == 6
    assert loaded_team.ordre == 1
    assert (await db_session.get(Poste, poste.id)).nom == "Chef de Bloc"
    loaded_ep = await db_session.get(EquipePoste, ep.id)
    assert loaded_ep is not None
    assert loaded_ep.ordre == 10
    loaded_user = await db_session.get(User, user.id)
    assert loaded_user is not None
    assert loaded_user.role == UserRole.manager
    assert loaded_user.acces_planning == AccesPlanning.ecriture_equipe
    assert loaded_user.is_active is True
    assert loaded_user.is_local_account is False
    assert (await db_session.get(ShiftType, shift_type.id)).utilisable_dans_roulement is True
    assert (await db_session.get(EquipePoste, ep.id)) is not None
    assert (await db_session.get(AffectationAgentPoste, aff.id)) is not None


async def test_unique_service_code(db_session: AsyncSession) -> None:
    db_session.add(Service(code="S1", nom="Service 1"))
    await db_session.flush()

    db_session.add(Service(code="S1", nom="Service 1 bis"))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_unique_departement_service_code_and_cross_service_allowed(
    db_session: AsyncSession,
) -> None:
    s1 = Service(code="S1", nom="Service 1")
    s2 = Service(code="S2", nom="Service 2")
    db_session.add_all([s1, s2])
    await db_session.flush()

    # Même code autorisé sur deux services différents
    d1 = Departement(code="EXP", nom="Exploitation S1", service_id=s1.id)
    d2 = Departement(code="EXP", nom="Exploitation S2", service_id=s2.id)
    db_session.add_all([d1, d2])
    await db_session.flush()

    # Doublon sur le même service refusé
    db_session.add(Departement(code="EXP", nom="Exploitation S1 dup", service_id=s1.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_unique_team_departement_nom_and_cross_dept_allowed(
    db_session: AsyncSession,
) -> None:
    s = Service(code="S1", nom="Service 1")
    db_session.add(s)
    await db_session.flush()

    d1 = Departement(code="D1", nom="Dept 1", service_id=s.id)
    d2 = Departement(code="D2", nom="Dept 2", service_id=s.id)
    db_session.add_all([d1, d2])
    await db_session.flush()

    # Même nom autorisé sur deux départements différents
    t1 = Team(nom="Quart 1", departement_id=d1.id)
    t2 = Team(nom="Quart 1", departement_id=d2.id)
    db_session.add_all([t1, t2])
    await db_session.flush()

    # Doublon (departement_id, nom) dans le même département refusé
    db_session.add(Team(nom="Quart 1", departement_id=d1.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_unique_poste_nom(db_session: AsyncSession) -> None:
    db_session.add(Poste(nom="Poste 1"))
    await db_session.flush()

    db_session.add(Poste(nom="Poste 1"))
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


async def test_invalid_departement_service_fk(db_session: AsyncSession) -> None:
    db_session.add(Departement(code="ORPHAN", nom="Orphelin", service_id=999999))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_affectation_agent_poste_date_range_check(
    db_session: AsyncSession,
) -> None:
    s = Service(code="SAFF", nom="Service Aff")
    db_session.add(s)
    await db_session.flush()
    d = Departement(code="DAFF", nom="Dept Aff", service_id=s.id)
    db_session.add(d)
    await db_session.flush()
    t = Team(nom="Team Aff", departement_id=d.id)
    p = Poste(nom="Poste Aff")
    u = User(matricule="UAFF", nom="Aff", prenom="Test")
    db_session.add_all([t, p, u])
    await db_session.flush()

    ep = EquipePoste(equipe_id=t.id, poste_id=p.id)
    db_session.add(ep)
    await db_session.flush()

    db_session.add(
        AffectationAgentPoste(
            user_id=u.id,
            equipe_poste_id=ep.id,
            poste_id=p.id,
            equipe_id=t.id,
            date_debut=date(2026, 6, 10),
            date_fin=date(2026, 6, 1),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


def test_role_to_acces_planning_and_removed_legacy_attributes() -> None:
    assert ROLE_TO_ACCES_PLANNING == {
        UserRole.admin: AccesPlanning.ecriture_tout,
        UserRole.cadre: AccesPlanning.ecriture_service,
        UserRole.manager: AccesPlanning.ecriture_equipe,
        UserRole.agent: AccesPlanning.lecture_seul,
    }
    for role, expected_acces in ROLE_TO_ACCES_PLANNING.items():
        u = User(matricule=f"R_{role.value}", nom="N", prenom="P", role=role)
        assert u.acces_planning == expected_acces

    for legacy_attr in (
        "n_chambre",
        "arret_navette",
        "manager",
        "cadre",
        "eligible_derogation_60h",
        "quotite",
        "contrat_heures",
        "is_cadre_astreinte",
        "is_chef_centrale",
        "is_delegataire_chef",
        "is_top5",
        "site_id",
    ):
        assert not hasattr(User, legacy_attr), f"Unexpected legacy attribute: {legacy_attr}"
    assert not hasattr(Team, "code")
    assert not hasattr(Team, "date_cloture")
    assert not hasattr(Poste, "code")
    assert not hasattr(Poste, "date_cloture")
    assert not hasattr(Poste, "equipe_id")
    assert not hasattr(Poste, "couleur")
    assert not hasattr(Departement, "couleur")


async def test_ordre_non_negative_and_new_bloc27_models(
    db_session: AsyncSession,
) -> None:
    s = Service(code="S27", nom="Service 27")
    db_session.add(s)
    await db_session.flush()

    # Departement ordre < 0 -> IntegrityError
    db_session.add(Departement(code="DNEG", nom="Neg", service_id=s.id, ordre=-1))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    s = Service(code="S27", nom="Service 27")
    db_session.add(s)
    await db_session.flush()
    d = Departement(code="D27", nom="Dept 27", service_id=s.id)
    db_session.add(d)
    await db_session.flush()
    assert d.ordre == 10

    t = Team(nom="Team 27", departement_id=d.id)
    p = Poste(nom="Poste 27")
    assert not hasattr(PlanRoulement, "type")
    pr = PlanRoulement(nom="PR 27", service_id=s.id, duree_semaines=1, sequence=[])
    jf = JourFerie(
        nom="Noël",
        jour=25,
        mois=12,
        date=None,
        type=TypeJourFerie.date_annuel,
        service_id=None,
    )
    jf_spec = JourFerie(
        nom="Pont spécifique",
        jour=None,
        mois=None,
        date=date(2026, 4, 6),
        type=TypeJourFerie.chome_specifique,
        service_id=None,
    )
    db_session.add_all([t, p, pr, jf, jf_spec])
    await db_session.flush()

    ep = EquipePoste(equipe_id=t.id, poste_id=p.id)
    db_session.add(ep)
    await db_session.flush()

    epjf = EquipePosteJourFerie(equipe_poste_id=ep.id, jour_ferie_id=jf.id)
    ep_id = ep.id
    jf_id = jf.id
    pr_id = pr.id
    p_id = p.id
    t_id = t.id
    aff_plan = AffectationPlanPoste(
        plan_roulement_id=pr_id,
        equipe_poste_id=ep_id,
        poste_id=p_id,
        equipe_id=t_id,
        date_debut=date(2026, 1, 1),
        date_fin=date(2026, 12, 31),
    )
    db_session.add_all([epjf, aff_plan])
    await db_session.commit()

    # Check date_range_valid sur AffectationPlanPoste
    db_session.add(
        AffectationPlanPoste(
            plan_roulement_id=pr_id,
            equipe_poste_id=ep_id,
            poste_id=p_id,
            equipe_id=t_id,
            date_debut=date(2026, 5, 10),
            date_fin=date(2026, 5, 1),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    # Check unicité (equipe_poste_id, jour_ferie_id)
    db_session.add(EquipePosteJourFerie(equipe_poste_id=ep_id, jour_ferie_id=jf_id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    # CheckConstraints JourFerie (type_date_consistency, jour_range, mois_range)
    for bad_jf in (
        JourFerie(
            nom="Annuel avec date",
            jour=1,
            mois=1,
            date=date(2026, 1, 1),
            type=TypeJourFerie.date_annuel,
        ),
        JourFerie(
            nom="Specifique avec jour/mois",
            jour=1,
            mois=1,
            date=date(2026, 1, 1),
            type=TypeJourFerie.chome_specifique,
        ),
        JourFerie(
            nom="Jour > 31",
            jour=32,
            mois=1,
            date=None,
            type=TypeJourFerie.date_annuel,
        ),
        JourFerie(
            nom="Mois > 12",
            jour=1,
            mois=13,
            date=None,
            type=TypeJourFerie.date_annuel,
        ),
    ):
        db_session.add(bad_jf)
        with pytest.raises(IntegrityError):
            await db_session.flush()
        await db_session.rollback()


async def test_circular_team_manager_and_user_equipe(db_session: AsyncSession) -> None:
    service = Service(code="CIRC", nom="Service Circulaire")
    db_session.add(service)
    await db_session.flush()

    dept = Departement(code="EXP", nom="Exploitation", service_id=service.id)
    db_session.add(dept)
    await db_session.flush()

    team = Team(nom="Quart 1", departement_id=dept.id)
    db_session.add(team)
    await db_session.flush()

    manager = User(
        matricule="MGR1",
        nom="Chef",
        prenom="Equipe",
        role=UserRole.manager,
        service_id=service.id,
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
