"""Exceptions applicatives structurées."""
from typing import Any


class AppError(Exception):
    """Exception métier/API normalisée au format docs/api.md."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        code: str,
        field: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.code = code
        self.field = field
        self.context = context or {}
