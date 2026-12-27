"""Authentification par clé d'API (intégration SI) et contrôle des rôles."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Annotated

from fastapi import Header

from .errors import ApiError


@dataclass(frozen=True)
class Principal:
    """Appelant authentifié : un rôle et un identifiant d'acteur pseudonyme."""

    role: str
    actor: str


def authenticate(keys: Mapping[str, str], candidate: str | None) -> Principal:
    """Retrouve le rôle d'une clé en comparaison à temps constant."""
    if not candidate:
        raise ApiError("UNAUTHENTICATED", "Clé d'API manquante", 401)
    role: str | None = None
    for key, key_role in keys.items():
        if hmac.compare_digest(key.encode(), candidate.encode()):
            role = key_role
    if role is None:
        raise ApiError("UNAUTHENTICATED", "Clé d'API invalide", 401)
    digest = hashlib.sha256(candidate.encode()).hexdigest()[:8]
    return Principal(role=role, actor=f"key-{digest}")


def require(keys: Mapping[str, str], *roles: str) -> Callable[..., Principal]:
    """Fabrique une dépendance FastAPI qui n'accepte que les rôles indiqués."""
    allowed = frozenset(roles)

    def dependency(
        x_api_key: Annotated[str | None, Header()] = None,
    ) -> Principal:
        principal = authenticate(keys, x_api_key)
        if principal.role not in allowed:
            raise ApiError("FORBIDDEN", "Rôle insuffisant pour cette action", 403)
        return principal

    return dependency
