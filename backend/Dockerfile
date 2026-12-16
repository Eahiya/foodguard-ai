# syntax=docker/dockerfile:1
# One Python image for the api, worker and beat services.
# Build context is the repository root so the shared `ml/` package can be installed too.
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

# libgomp1: OpenMP runtime that the LightGBM wheel links against.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd -r app && useradd -r -g app -d /srv app
WORKDIR /srv

# Install dependencies first (cached layer), then the source. The base image's pip 24
# resolver backtracks for an hour on this dependency set; a current pip takes seconds.
COPY backend/pyproject.toml backend/pyproject.toml
COPY ml/pyproject.toml ml/pyproject.toml
# Optional CA bundle for networks with TLS inspection (see docker/compose.extra-ca.yml).
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi \
 && mkdir -p backend/app ml/foodguard_ml \
 && pip install --upgrade "pip>=25" \
 && pip install -e ./backend -e "./ml[era5]"

COPY backend/ backend/
COPY ml/ ml/
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN sed -i "s/\r$//" /usr/local/bin/entrypoint.sh \
 && chmod +x /usr/local/bin/entrypoint.sh \
 && mkdir -p ml/data ml/artefacts /srv/docs \
 && chown -R app:app /srv

# No USER line: entrypoint.sh drops root to the owner of the mounted ml/data folder.
WORKDIR /srv/backend
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
EXPOSE 8000
ENTRYPOINT ["entrypoint.sh"]
CMD ["api"]
