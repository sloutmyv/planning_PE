"""Schémas Pydantic de l'API."""
from app.schemas.admin import AdminDashboardCounts, AdminDashboardOut
from app.schemas.agent import AgentBase, AgentCreate, AgentOut, AgentUpdate
from app.schemas.auth import LoginRequest, TokenResponse, UserAuthOut
from app.schemas.common import (
    HEX_COLOR_RE,
    PaginatedResponse,
    build_paginated,
    normalize_optional_str,
    validate_optional_hex_color,
    validate_required_hex_color,
)
from app.schemas.departement import (
    DepartementBase,
    DepartementCreate,
    DepartementOut,
    DepartementUpdate,
)
from app.schemas.plan_journalier import (
    PlanJournalierBase,
    PlanJournalierCreate,
    PlanJournalierOut,
    PlanJournalierUpdate,
)
from app.schemas.plan_roulement import (
    PlanRoulementCreate,
    PlanRoulementOut,
    PlanRoulementUpdate,
    SequenceJour,
    SequenceSemaine,
    validate_sequence_against_duration,
)
from app.schemas.poste import PosteBase, PosteCreate, PosteOut, PosteUpdate
from app.schemas.shift_type import (
    ShiftTypeBase,
    ShiftTypeCreate,
    ShiftTypeOut,
    ShiftTypeUpdate,
)
from app.schemas.site import SiteBase, SiteCreate, SiteOut, SiteUpdate
from app.schemas.team import (
    ManagerOptionOut,
    TeamBase,
    TeamCreate,
    TeamOut,
    TeamUpdate,
)

__all__ = [
    "AdminDashboardCounts",
    "AdminDashboardOut",
    "AgentBase",
    "AgentCreate",
    "AgentOut",
    "AgentUpdate",
    "DepartementBase",
    "DepartementCreate",
    "DepartementOut",
    "DepartementUpdate",
    "HEX_COLOR_RE",
    "LoginRequest",
    "ManagerOptionOut",
    "PaginatedResponse",
    "PlanJournalierBase",
    "PlanJournalierCreate",
    "PlanJournalierOut",
    "PlanJournalierUpdate",
    "PlanRoulementCreate",
    "PlanRoulementOut",
    "PlanRoulementUpdate",
    "PosteBase",
    "PosteCreate",
    "PosteOut",
    "PosteUpdate",
    "SequenceJour",
    "SequenceSemaine",
    "ShiftTypeBase",
    "ShiftTypeCreate",
    "ShiftTypeOut",
    "ShiftTypeUpdate",
    "SiteBase",
    "SiteCreate",
    "SiteOut",
    "SiteUpdate",
    "TeamBase",
    "TeamCreate",
    "TeamOut",
    "TeamUpdate",
    "TokenResponse",
    "UserAuthOut",
    "build_paginated",
    "normalize_optional_str",
    "validate_optional_hex_color",
    "validate_required_hex_color",
    "validate_sequence_against_duration",
]
