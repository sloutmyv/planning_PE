"""Modèle ShiftType (type de créneau / shift)."""
from sqlalchemy import Boolean, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.core.database import Base, TimestampMixin

VALID_SHIFT_TYPE_CATEGORIES = frozenset({"travail", "repos", "astreinte"})


class ShiftType(TimestampMixin, Base):
    __tablename__ = "shift_types"
    __table_args__ = (
        CheckConstraint(
            "categorie IN ('travail', 'repos', 'astreinte')",
            name="ck_shift_types_categorie",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    couleur: Mapped[str] = mapped_column(String(7), nullable=False)
    utilisable_dans_roulement: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    categorie: Mapped[str] = mapped_column(
        String(20), default="travail", server_default="travail", nullable=False
    )
    est_heure_repos: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )

    @validates("categorie")
    def _validate_categorie(self, _key: str, value: str) -> str:
        if getattr(self, "_syncing_cat", False):
            return value
        if value in VALID_SHIFT_TYPE_CATEGORIES:
            self._syncing_cat = True
            try:
                self.est_heure_repos = value == "repos"
            finally:
                self._syncing_cat = False
        return value

    @validates("est_heure_repos")
    def _validate_est_heure_repos(self, _key: str, value: bool) -> bool:
        if getattr(self, "_syncing_cat", False):
            return value
        flag = bool(value)
        self._syncing_cat = True
        try:
            if flag:
                self.categorie = "repos"
            else:
                current_cat = self.__dict__.get("categorie")
                if current_cat is None or current_cat == "repos":
                    self.categorie = "travail"
        finally:
            self._syncing_cat = False
        return flag
