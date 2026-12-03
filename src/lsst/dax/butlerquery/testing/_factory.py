from __future__ import annotations

from collections.abc import Mapping

from lsst.daf.butler import Butler

__all__ = ["FixedButlerFactory"]


class FixedButlerFactory:
    """A `ButlerFactory` that hands out pre-built Butlers by label.

    It records the access token of every call so tests can check how the
    service passes credentials.  It does not close the Butlers it was given;
    their owner does.

    Parameters
    ----------
    butlers : `~collections.abc.Mapping` [`str`, `~lsst.daf.butler.Butler`]
        Butler to return for each repository label.
    """

    def __init__(self, butlers: Mapping[str, Butler]) -> None:
        self._butlers = dict(butlers)
        self.tokens: list[str | None] = []

    def create_butler(self, label: str, *, access_token: str | None = None) -> Butler:
        """Return the Butler registered for ``label``.

        Raises
        ------
        KeyError
            Raised for an unknown label, as `LabeledButlerFactory` does.
        """
        self.tokens.append(access_token)
        return self._butlers[label]

    def close(self) -> None:
        """Do nothing; the Butlers belong to the caller."""
