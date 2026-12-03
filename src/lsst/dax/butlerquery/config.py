"""Service configuration, read from ``BUTLER_QUERY_*`` environment
variables.
"""

from __future__ import annotations

import os
from enum import StrEnum
from pathlib import Path

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict
from safir.logging import LogLevel, Profile

__all__ = ["DEFAULT_TOKEN_FILE", "Config", "CredentialsMode", "TokenUnavailableError"]

DEFAULT_TOKEN_FILE = Path("/run/secrets/butler_token")
"""Where static mode looks for the operator's RSP token by default."""

_DEV_TOKEN_ENV = "BUTLER_RUBIN_ACCESS_TOKEN"  # noqa: S105 (a variable name, not a secret)
"""Environment variable that daf_butler already honours; accepted as a
development fallback in static mode.
"""


class CredentialsMode(StrEnum):
    """How the service obtains a Butler for each request."""

    delegated = "delegated"
    """Phalanx: a per-request RemoteButler built with the caller's
    Gafaelfawr delegated token (``X-Auth-Request-Token``).
    """

    static = "static"
    """One-off ``docker run``: a RemoteButler built with the operator's own
    RSP token, read from a mounted file.
    """

    direct = "direct"
    """One-off ``docker run`` next to a repository: a read-only
    DirectButler.  Registry database credentials, if any, come from a
    mounted ``db-auth.yaml``.
    """

    @property
    def is_single_user(self) -> bool:
        """Whether every caller acts with the operator's identity."""
        return self is not CredentialsMode.delegated


class TokenUnavailableError(RuntimeError):
    """Raised in static mode when no RSP token can be found."""


class Config(BaseSettings):
    """Configuration for the butler-query service."""

    model_config = SettingsConfigDict(env_prefix="BUTLER_QUERY_", case_sensitive=False)

    name: str = Field("butler-query", description="Application name, used in logs and metadata.")

    path_prefix: str = Field("/api/butler-query", description="URL path prefix for all public routes.")

    credentials: CredentialsMode = Field(
        CredentialsMode.delegated, description="How to obtain a Butler: delegated, static or direct."
    )

    repositories: dict[str, str] | None = Field(
        None,
        description=(
            "Mapping of repository label to Butler config URI, as JSON. If unset, the daf_butler "
            "repository index (DAF_BUTLER_REPOSITORY_INDEX / DAF_BUTLER_REPOSITORIES) is used."
        ),
    )

    token_file: Path = Field(
        DEFAULT_TOKEN_FILE, description="File holding the operator's RSP token (static mode only)."
    )

    base_url: HttpUrl | None = Field(
        None,
        description=(
            "Public base URL used to build absolute accessURLs in service descriptors. Must be "
            "reachable from Firefly (not localhost if Firefly runs in a container)."
        ),
    )

    allow_shared: bool = Field(
        False,
        description=(
            "Allow static or direct mode to listen on a non-loopback address. Anyone who can reach "
            "such a service queries with the operator's identity."
        ),
    )

    log_level: LogLevel = Field(LogLevel.INFO, description="Logging level.")

    log_profile: Profile = Field(Profile.development, description="Logging profile.")

    def read_static_token(self) -> str:
        """Return the operator's RSP token for static mode.

        The token is read from `token_file`; ``BUTLER_RUBIN_ACCESS_TOKEN``
        is accepted as a fallback for development.  The token value is never
        logged or included in error messages.

        Raises
        ------
        TokenUnavailableError
            Raised if neither source provides a non-empty token.
        """
        if self.token_file.is_file():
            token = self.token_file.read_text().strip()
            if token:
                return token
        token = os.environ.get(_DEV_TOKEN_ENV, "").strip()
        if token:
            return token
        raise TokenUnavailableError(
            f"Static credentials mode needs an RSP token in {self.token_file} "
            f"(or {_DEV_TOKEN_ENV} for development)."
        )
