# dax_butlerquery

Butler-native query services for Firefly: a FastAPI service that will turn
Butler queries (collections, dataset types, dimension records, data IDs,
datasets, calibration certifications) into VOTables with DataLink service
descriptors, written once against the public `lsst.daf.butler.Butler` API so
the same code serves a `DirectButler` or a `RemoteButler`.

**Status: scaffold only.** The package layout, configuration, credentials
modes, test fixtures, container image and CI are in place, with a single
`/{repository}/health` endpoint. No query endpoints exist yet.

## Layout

```
src/lsst/dax/butlerquery/
  config.py               BUTLER_QUERY_* settings, credentials modes
  main.py                 create_app() FastAPI factory
  cli.py                  `butler-query serve` (with the loopback rule)
  dependencies/butler.py  per-request Butler for delegated/static/direct
  handlers/internal.py    "/" metadata for Kubernetes probes
  handlers/external.py    routes under /api/butler-query
  models.py               JSON response models
  testing/                shared test repository builder, FixedButlerFactory
tests/
  conftest.py             the two-backend fixtures
  config/basic/server.yaml  vendored config for create_test_server
```

## Routes

| Route | Purpose |
| --- | --- |
| `GET /` | Safir application metadata (not exposed by the ingress) |
| `GET /api/butler-query/` | Service name, version, credentials mode, daf_butler version |
| `GET /api/butler-query/{repository}/health` | One cheap Butler round trip: Butler class, dimension universe, collection count |
| `GET /api/butler-query/docs` | OpenAPI UI |

## Development

Python 3.13 or later is required (the in-process Butler server used by the
tests needs it).

```sh
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
pytest
ruff check src tests && ruff format --check src tests
mypy src tests
```

### Tests and the shared repository

Every test that takes the `butler` or `client` fixture runs twice:

- **direct**: a read-only `DirectButler` over an on-disk SQLite repository,
  opened the way direct mode opens a real one.
- **remote**: a `RemoteButler` talking to daf_butler's real Butler server
  app in-process, via `lsst.daf.butler.tests.server.create_test_server`
  (S3 mocked with moto). The repository is populated through the server's
  own `DirectButler`.

Both are filled by `lsst.dax.butlerquery.testing.populate`, which loads
daf_butler's `tests/registry_data` exports (`base.yaml`, `datasets.yaml`,
`spatial.yaml`, `lsstcam-subset.yaml`) and then adds what those exports lack:
collection docs, a nested CHAINED collection, a TAGGED collection and a
CALIBRATION collection whose certifications cover adjacent, time-overlapping
(for different data IDs), open-start and open-ended validity ranges. The
exact content is listed in the docstring of `testing/_repo.py` and checked by
`tests/test_fixture_repo.py`.

`create_populated_sqlite_registry` is not used for the served repositories:
its `sqlite://` database exists per connection, and FastAPI runs Butler calls
in worker threads, which would see an empty database.

Nothing in CI touches a production Butler.

### Updating daf_butler

`lsst-daf-butler` is pinned exactly in `pyproject.toml`, because
`lsst.daf.butler.tests.server` is test-support code, not a public API. To
bump it:

1. Change both pins in `pyproject.toml`.
2. Compare `tests/config/basic/server.yaml` with daf_butler's
   `tests/config/basic/server.yaml` at the matching `w.YYYY.WW` tag, and with
   `create_test_server`'s expectations (bucket names).
3. Run the tests.

## Credentials modes and running

One image runs in three modes, chosen by `BUTLER_QUERY_CREDENTIALS`.

| Mode | Where | Butler | Credential |
| --- | --- | --- | --- |
| `delegated` (default) | Phalanx | `RemoteButler` per request | Gafaelfawr delegated token from `X-Auth-Request-Token`; requests without one get 401 before any Butler is built |
| `static` | `docker run` on a laptop or VM | `RemoteButler` | The operator's RSP token (scope `read:image`) in a mounted file, checked once at startup |
| `direct` | `docker run` next to a repository | read-only `DirectButler` | `db-auth.yaml` for PostgreSQL, none for SQLite |

Settings (environment variables):

| Variable | Default | Meaning |
| --- | --- | --- |
| `BUTLER_QUERY_CREDENTIALS` | `delegated` | `delegated`, `static` or `direct` |
| `BUTLER_QUERY_REPOSITORIES` | unset | JSON `{"label": "butler config URI"}`; unset means the daf_butler repository index |
| `BUTLER_QUERY_TOKEN_FILE` | `/run/secrets/butler_token` | Token file for static mode (`BUTLER_RUBIN_ACCESS_TOKEN` is a development fallback) |
| `BUTLER_QUERY_BASE_URL` | unset | Public base URL for descriptor accessURLs (not used yet) |
| `BUTLER_QUERY_ALLOW_SHARED` | `false` | Allow static/direct mode on a non-loopback address |
| `BUTLER_QUERY_PATH_PREFIX` | `/api/butler-query` | URL prefix |
| `BUTLER_QUERY_LOG_LEVEL`, `BUTLER_QUERY_LOG_PROFILE` | `INFO`, `development` | Safir logging |

Tokens are read from a file so they do not show in `docker inspect` or
process listings, and never appear in logs or error messages.

### Without Docker

```sh
BUTLER_QUERY_CREDENTIALS=direct \
BUTLER_QUERY_REPOSITORIES='{"myrepo": "/path/to/repo"}' \
butler-query serve            # listens on 127.0.0.1:8080
curl http://127.0.0.1:8080/api/butler-query/myrepo/health
```

In static and direct modes `butler-query serve` refuses a non-loopback
`--host` unless `BUTLER_QUERY_ALLOW_SHARED=true`, because anyone who can
reach the service queries with the operator's identity.

### One-off Docker, RemoteButler (static)

```sh
docker build -t butler-query .
docker run --rm -p 127.0.0.1:8080:8080 \
  -e BUTLER_QUERY_CREDENTIALS=static \
  -e BUTLER_QUERY_REPOSITORIES='{"dp1": "https://data.lsst.cloud/api/butler/repo/dp1/butler.yaml"}' \
  -v ~/.rsp-token:/run/secrets/butler_token:ro \
  butler-query
```

### One-off Docker, DirectButler (direct)

```sh
docker run --rm -p 127.0.0.1:8080:8080 \
  -e BUTLER_QUERY_CREDENTIALS=direct \
  -e BUTLER_QUERY_REPOSITORIES='{"local": "/repo"}' \
  -v /path/to/repo:/repo:ro \
  -v ~/.lsst/db-auth.yaml:/run/secrets/db-auth.yaml:ro \
  butler-query
```

Inside the container the service has to listen on all interfaces, and it
cannot see how the port is published on the host, so in static and direct
modes it prints a warning instead of refusing to start. Always publish with
`-p 127.0.0.1:...` unless you mean to share it.

## License

BSD 3-Clause; see [LICENSE](LICENSE).
