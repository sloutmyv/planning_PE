"""Service d'authentification Active Directory / LDAP via ldap3."""
import asyncio
import logging
import ssl
from dataclasses import dataclass, field
from typing import Any

from ldap3 import NONE, Connection, Server, Tls
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars

from app.core.config import settings

logger = logging.getLogger(__name__)

_SEARCH_ATTRIBUTES = [
    "displayName",
    "givenName",
    "sn",
    "mail",
    "department",
    "memberOf",
]


@dataclass(slots=True)
class LDAPUserInfo:
    """Informations utilisateur extraites de l'annuaire LDAP."""

    matricule: str
    nom: str
    prenom: str
    email: str | None = None
    department: str | None = None
    member_of: list[str] = field(default_factory=list)


def _attr_str(entry: Any, name: str) -> str:
    if not hasattr(entry, name):
        return ""
    attr = getattr(entry, name)
    value = getattr(attr, "value", None)
    if value is None:
        return ""
    if isinstance(value, list):
        return str(value[0]).strip() if value else ""
    return str(value).strip()


def _attr_list(entry: Any, name: str) -> list[str]:
    if not hasattr(entry, name):
        return []
    attr = getattr(entry, name)
    values = getattr(attr, "values", None)
    if not values:
        return []
    return [str(v) for v in values if v is not None]


def _extract_names(entry: Any, matricule: str) -> tuple[str, str]:
    sn = _attr_str(entry, "sn")
    given_name = _attr_str(entry, "givenName")
    display_name = _attr_str(entry, "displayName")

    if not sn and not given_name and display_name:
        parts = display_name.split(None, 1)
        given_name = parts[0]
        sn = parts[1] if len(parts) > 1 else ""
    elif not sn and display_name:
        parts = display_name.split(None, 1)
        sn = parts[1] if len(parts) > 1 else parts[0]

    if not sn:
        sn = matricule

    return sn, given_name


class LDAPService:
    """Client LDAP pour authentifier les utilisateurs par matricule et mot de passe."""

    def __init__(
        self,
        server: str | None = None,
        base_dn: str | None = None,
        bind_dn: str | None = None,
        bind_password: str | None = None,
        user_attr: str | None = None,
        use_ssl: bool | None = None,
        verify_tls: bool | None = None,
        timeout: int | None = None,
    ) -> None:
        self.server = settings.LDAP_SERVER if server is None else server
        self.base_dn = settings.LDAP_BASE_DN if base_dn is None else base_dn
        self.bind_dn = settings.LDAP_BIND_DN if bind_dn is None else bind_dn
        self.bind_password = (
            settings.LDAP_BIND_PASSWORD if bind_password is None else bind_password
        )
        self.user_attr = settings.LDAP_USER_ATTR if user_attr is None else user_attr
        self.use_ssl = settings.LDAP_USE_SSL if use_ssl is None else use_ssl
        self.verify_tls = settings.LDAP_VERIFY_TLS if verify_tls is None else verify_tls
        self.timeout = settings.LDAP_TIMEOUT if timeout is None else timeout

    def _build_server(self) -> Server:
        use_ssl = self.use_ssl or self.server.lower().startswith("ldaps://")
        tls_config = None
        if use_ssl:
            validate = ssl.CERT_REQUIRED if self.verify_tls else ssl.CERT_NONE
            tls_config = Tls(validate=validate)
        return Server(
            self.server,
            use_ssl=use_ssl,
            tls=tls_config,
            connect_timeout=self.timeout,
            get_info=NONE,
        )

    def _authenticate_sync(
        self, matricule: str, password: str
    ) -> LDAPUserInfo | None:
        escaped_matricule = escape_filter_chars(matricule)
        attrs = dict.fromkeys([self.user_attr, "sAMAccountName", "uid"])
        clauses = "".join(f"({attr}={escaped_matricule})" for attr in attrs if attr)
        search_filter = f"(|{clauses})"
        server = self._build_server()

        try:
            service_kwargs: dict[str, Any] = {
                "auto_bind": True,
                "receive_timeout": self.timeout,
            }
            if self.bind_dn:
                service_kwargs["user"] = self.bind_dn
                service_kwargs["password"] = self.bind_password

            with Connection(server, **service_kwargs) as service_conn:
                service_conn.search(
                    search_base=self.base_dn,
                    search_filter=search_filter,
                    attributes=_SEARCH_ATTRIBUTES,
                )
                if not service_conn.entries:
                    return None
                entry = service_conn.entries[0]
                user_dn = entry.entry_dn

            with Connection(
                server,
                user=user_dn,
                password=password,
                auto_bind=True,
                receive_timeout=self.timeout,
            ) as user_conn:
                if not user_conn.bound:
                    return None

            nom, prenom = _extract_names(entry, matricule)
            email = _attr_str(entry, "mail") or None
            department = _attr_str(entry, "department") or None
            member_of = _attr_list(entry, "memberOf")

            return LDAPUserInfo(
                matricule=matricule,
                nom=nom,
                prenom=prenom,
                email=email,
                department=department,
                member_of=member_of,
            )
        except (LDAPException, OSError) as exc:
            logger.warning("Échec authentification LDAP pour %s: %s", matricule, exc)
            return None

    async def authenticate(
        self, matricule: str, password: str
    ) -> LDAPUserInfo | None:
        """Authentifie un utilisateur contre l'annuaire LDAP sans bloquer l'event loop."""
        cleaned = matricule.strip()
        if not cleaned or not password or not self.server or not self.base_dn:
            return None
        return await asyncio.to_thread(self._authenticate_sync, cleaned, password)


def get_ldap_service() -> LDAPService:
    """Fournisseur injectable du service LDAP."""
    return LDAPService()
