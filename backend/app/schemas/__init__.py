"""Schémas Pydantic de l'API."""
from app.schemas.admin import AdminDashboardCounts, AdminDashboardOut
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
from app.schemas.site import SiteBase, SiteCreate, SiteOut, SiteUpdate

__all__ = [
    "AdminDashboardCounts",
    "AdminDashboardOut",
    "DepartementBase",
    "DepartementCreate",
    "DepartementOut",
    "DepartementUpdate",
    "HEX_COLOR_RE",
    "LoginRequest",
    "PaginatedResponse",
    "SiteBase",
    "SiteCreate",
    "SiteOut",
    "SiteUpdate",
    "TokenResponse",
    "UserAuthOut",
    "build_paginated",
    "normalize_optional_str",
    "validate_optional_hex_color",
    "validate_required_hex_color",
]
