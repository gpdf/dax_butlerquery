"""``butler-query`` command-line interface."""

from __future__ import annotations

import ipaddress
import socket

import click
import uvicorn

from .config import Config

__all__ = ["is_loopback", "main"]


def is_loopback(host: str) -> bool:
    """Return whether ``host`` resolves only to loopback addresses."""
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(info[4][0]).is_loopback for info in infos)


def check_bind_address(config: Config, host: str, *, in_container: bool = False) -> None:
    """Refuse to share a single-user service unless explicitly allowed.

    In static and direct modes every caller acts with the operator's
    identity, so listening on anything but loopback must be an explicit
    choice (``BUTLER_QUERY_ALLOW_SHARED=true``).

    Inside a container the service has to listen on all interfaces for
    Docker's port mapping to work, and cannot see whether the host side is
    published on loopback only (``-p 127.0.0.1:8080:8080``).  With
    ``in_container`` the check is relaxed to a warning.

    Raises
    ------
    click.UsageError
        Raised if the address is not allowed.
    """
    if not config.credentials.is_single_user or config.allow_shared or is_loopback(host):
        return
    if in_container:
        click.echo(
            f"WARNING: {config.credentials.value} mode: publish this container on loopback only "
            "(docker run -p 127.0.0.1:8080:8080 ...); anyone who can reach it queries with your identity.",
            err=True,
        )
        return
    raise click.UsageError(
        f"Refusing to listen on {host!r} in {config.credentials.value} mode: anyone who can reach "
        "the service would query with your identity. Bind to 127.0.0.1, or set "
        "BUTLER_QUERY_ALLOW_SHARED=true to share it deliberately."
    )


@click.group()
def main() -> None:
    """Butler-native query services for Firefly."""


@main.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="Address to listen on.")
@click.option("--port", default=8080, show_default=True, type=int, help="Port to listen on.")
@click.option(
    "--in-container",
    is_flag=True,
    hidden=True,
    help="Running in the Docker image; see check_bind_address.",
)
def serve(host: str, port: int, in_container: bool) -> None:
    """Run the service with uvicorn, configured from BUTLER_QUERY_* variables."""
    config = Config()
    check_bind_address(config, host, in_container=in_container)
    uvicorn.run(
        "lsst.dax.butlerquery.main:create_app",
        factory=True,
        host=host,
        port=port,
        proxy_headers=config.credentials.value == "delegated",
    )
