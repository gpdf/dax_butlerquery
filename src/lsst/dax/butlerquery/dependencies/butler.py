"""Per-request Butler construction for the three credentials modes."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Protocol

from fastapi import Depends, Header, HTTPException, Path, Request, status

from lsst.daf.butler import Butler, LabeledButlerFactory

from ..config import Config, CredentialsMode

__all__ = ["ButlerDep", "ButlerFactory", "ButlerSource", "butler_dependency"]


class ButlerFactory(Protocol):
    """Anything that can build a Butler for a repository label.

    `lsst.daf.butler.LabeledButlerFactory` satisfies this; tests substitute
    a factory that hands back pre-built Butlers.
    """

    def create_butler(self, label: str, *, access_token: str | None = None) -> Butler:
        """Return a Butler for ``label``, acting as the owner of
        ``access_token`` when the repository is remote.
        """
        ...

    def close(self) -> None:
        """Release any resources held by the factory."""
        ...


class ButlerSource:
    """Turns a repository label and the request's credentials into a Butler.

    One instance lives on ``app.state`` for the life of the application.

    Parameters
    ----------
    config : `Config`
        Service configuration.
    factory : `ButlerFactory`, optional
        Factory to use.  If not given, a read-only `LabeledButlerFactory`
        over ``config.repositories`` (or the daf_butler repository index) is
        created.
    """

    def __init__(self, config: Config, factory: ButlerFactory | None = None) -> None:
        self.mode = config.credentials
        self.factory: ButlerFactory = (
            factory if factory is not None else LabeledButlerFactory(config.repositories, writeable=False)
        )
        # In static mode the operator's token is read once, at startup.
        self._static_token = config.read_static_token() if self.mode is CredentialsMode.static else None

    def get_butler(self, label: str, delegated_token: str | None) -> Butler:
        """Return a Butler for one request.

        Parameters
        ----------
        label : `str`
            Repository label from the URL.
        delegated_token : `str` or `None`
            Gafaelfawr delegated token from ``X-Auth-Request-Token``; only
            used, and required, in delegated mode.
        """
        match self.mode:
            case CredentialsMode.delegated:
                if not delegated_token:
                    # Reject before any Butler is built.
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing delegated token."
                    )
                token: str | None = delegated_token
            case CredentialsMode.static:
                token = self._static_token
            case CredentialsMode.direct:
                token = None
        try:
            return self.factory.create_butler(label, access_token=token)
        except KeyError:
            # LabeledButlerFactory raises KeyError for an unknown label.  The
            # label comes from the URL, so it is safe to echo back.
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown repository {label!r}."
            ) from None

    def check_repositories(self, labels: Iterable[str]) -> None:
        """Make one cheap call to each repository, to catch bad credentials
        at startup.

        Raises
        ------
        RuntimeError
            Raised, without the token, if any repository cannot be reached.
        """
        for label in labels:
            try:
                self.factory.create_butler(label, access_token=self._static_token).collections.query("*")
            except Exception as e:
                raise RuntimeError(
                    f"Startup check of repository {label!r} failed ({type(e).__name__}). Check that "
                    "the repository URL is reachable and the token is valid, unexpired and has the "
                    "read:image scope."
                ) from None

    def close(self) -> None:
        """Close the underlying factory."""
        self.factory.close()


def butler_dependency(
    request: Request,
    repository: Annotated[str, Path(description="Repository label, e.g. dp1.")],
    x_auth_request_token: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> Butler:
    """Provide a Butler for the ``{repository}`` in the path.

    Each request gets its own Butler (a clone of a shared DirectButler, or a
    new RemoteButler carrying the request's token), so in delegated mode one
    user's rights never leak into another user's request.  As in Butler
    server, per-request instances are not closed explicitly; the factory
    owns the shared resources and is closed at shutdown.
    """
    source: ButlerSource = request.app.state.butler_source
    return source.get_butler(repository, x_auth_request_token)


ButlerDep = Annotated[Butler, Depends(butler_dependency)]
"""Shorthand for handlers that need a Butler."""
