"""Configuration and credential-handling rules that need no Butler."""

from __future__ import annotations

from pathlib import Path

import click
import pytest

from lsst.dax.butlerquery.cli import check_bind_address, is_loopback
from lsst.dax.butlerquery.config import Config, CredentialsMode, TokenUnavailableError


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("BUTLER_QUERY_CREDENTIALS", "BUTLER_QUERY_PATH_PREFIX"):
        monkeypatch.delenv(name, raising=False)
    config = Config()
    assert config.credentials is CredentialsMode.delegated
    assert config.path_prefix == "/api/butler-query"


def test_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUTLER_QUERY_CREDENTIALS", "static")
    monkeypatch.setenv("BUTLER_QUERY_REPOSITORIES", '{"dp1": "https://example.org/api/butler/repo/dp1"}')
    config = Config()
    assert config.credentials is CredentialsMode.static
    assert config.repositories == {"dp1": "https://example.org/api/butler/repo/dp1"}


def test_static_token_from_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BUTLER_RUBIN_ACCESS_TOKEN", raising=False)
    token_file = tmp_path / "token"
    token_file.write_text("secret-from-file\n")
    assert Config(token_file=token_file).read_static_token() == "secret-from-file"


def test_static_token_env_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUTLER_RUBIN_ACCESS_TOKEN", "secret-from-env")
    assert Config(token_file=tmp_path / "missing").read_static_token() == "secret-from-env"


def test_static_token_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BUTLER_RUBIN_ACCESS_TOKEN", raising=False)
    with pytest.raises(TokenUnavailableError):
        Config(token_file=tmp_path / "missing").read_static_token()


@pytest.mark.parametrize(
    ("host", "expected"), [("127.0.0.1", True), ("::1", True), ("localhost", True), ("0.0.0.0", False)]
)
def test_is_loopback(host: str, expected: bool) -> None:
    assert is_loopback(host) is expected


@pytest.mark.parametrize("mode", [CredentialsMode.static, CredentialsMode.direct])
def test_single_user_modes_refuse_shared_address(mode: CredentialsMode) -> None:
    check_bind_address(Config(credentials=mode), "127.0.0.1")
    with pytest.raises(click.UsageError):
        check_bind_address(Config(credentials=mode), "0.0.0.0")
    check_bind_address(Config(credentials=mode, allow_shared=True), "0.0.0.0")
    # In the container image the host-side mapping decides; warn only.
    check_bind_address(Config(credentials=mode), "0.0.0.0", in_container=True)


def test_delegated_mode_may_listen_anywhere() -> None:
    check_bind_address(Config(credentials=CredentialsMode.delegated), "0.0.0.0")
