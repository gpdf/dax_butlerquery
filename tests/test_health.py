"""Health endpoint, run against both Butler backends."""

from __future__ import annotations

from fastapi.testclient import TestClient
from lsst.daf.butler import Butler

from lsst.dax.butlerquery.testing import FixedButlerFactory

from .conftest import REPO_LABEL

PREFIX = "/api/butler-query"


def test_health(client: TestClient, butler: Butler, backend: str) -> None:
    response = client.get(f"{PREFIX}/{REPO_LABEL}/health")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok"
    assert body["repository"] == REPO_LABEL
    assert body["butler_class"] == {"direct": "DirectButler", "remote": "RemoteButler"}[backend]
    assert body["dimension_universe"] == {
        "namespace": butler.dimensions.namespace,
        "version": butler.dimensions.version,
    }
    # 2 runs + CALIBRATION + TAGGED + 2 chains, at least; the export files
    # may add more runs over time.
    assert body["collection_count"] >= 6


def test_unknown_repository(client: TestClient) -> None:
    response = client.get(f"{PREFIX}/no-such-repo/health")
    assert response.status_code == 404


def test_service_index(client: TestClient) -> None:
    response = client.get(f"{PREFIX}/")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "butler-query"
    assert body["credentials"] == "direct"


def test_internal_root(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["name"] == "butler-query"


def test_delegated_token_passed_through(butler: Butler) -> None:
    from lsst.dax.butlerquery.config import Config, CredentialsMode
    from lsst.dax.butlerquery.main import create_app

    factory = FixedButlerFactory({REPO_LABEL: butler})
    app = create_app(Config(credentials=CredentialsMode.delegated), butler_factory=factory)
    with TestClient(app) as test_client:
        # No Gafaelfawr token: rejected before any Butler is built.
        response = test_client.get(f"{PREFIX}/{REPO_LABEL}/health")
        assert response.status_code == 401
        assert factory.tokens == []

        response = test_client.get(
            f"{PREFIX}/{REPO_LABEL}/health", headers={"X-Auth-Request-Token": "user-token"}
        )
        assert response.status_code == 200
        assert factory.tokens == ["user-token"]
