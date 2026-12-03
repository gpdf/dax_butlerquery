# syntax=docker/dockerfile:1
#
# One image, three credentials modes, chosen at run time with
# BUTLER_QUERY_CREDENTIALS (delegated | static | direct).  See README.md for
# example docker run commands.  Modelled on the lsst-sqre/sia image.

FROM python:3.13-slim-bookworm AS base-image

# Apply security patches to the base image.
RUN apt-get update \
    && apt-get -y upgrade \
    && rm -rf /var/lib/apt/lists/*

FROM base-image AS install-image

RUN pip install --no-cache-dir uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_CACHE=1

RUN uv venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv PATH="/opt/venv/bin:$PATH"

WORKDIR /workdir
COPY . /workdir
# .git is not in the build context (see .dockerignore), so setuptools_scm
# takes the version from this build argument; CI passes the real version.
ARG VERSION=0.0.0
RUN SETUPTOOLS_SCM_PRETEND_VERSION_FOR_LSST_DAX_BUTLERQUERY=${VERSION} \
    uv pip install --no-cache .

FROM base-image AS runtime-image

RUN useradd --create-home appuser

COPY --from=install-image /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Defaults; override at run time.
#   delegated: Phalanx, per-request RemoteButler with the Gafaelfawr token.
#   static:    RemoteButler with the operator's token mounted at
#              /run/secrets/butler_token (BUTLER_QUERY_TOKEN_FILE).
#   direct:    read-only DirectButler; mount the repository and, for
#              PostgreSQL, a db-auth.yaml (LSST_DB_AUTH points at it).
ENV BUTLER_QUERY_CREDENTIALS=delegated \
    BUTLER_QUERY_TOKEN_FILE=/run/secrets/butler_token \
    LSST_DB_AUTH=/run/secrets/db-auth.yaml \
    BUTLER_QUERY_LOG_PROFILE=production

USER appuser
EXPOSE 8080

# The service must listen on all interfaces inside the container.  In static
# and direct modes publish it on loopback only (-p 127.0.0.1:8080:8080);
# --in-container turns the loopback refusal into a startup warning, because
# the container cannot see the host-side mapping.
CMD ["butler-query", "serve", "--host", "0.0.0.0", "--port", "8080", "--in-container"]
