FROM node:26.13.1-bookworm-slim@sha256:0042e17d232a87a2cd485be1da7900fca4d10a4ad11b29e9285da1d2e54798c9 AS web
WORKDIR /build
ENV NEXT_TELEMETRY_DISABLED=1
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.11.15@sha256:e590846f4776907b254ac0f44b5b380347af5d90d668138ca7938d1b0c2f98d3 AS uv

FROM python:3.13.13-slim-bookworm@sha256:355bfa66770995d7e9a0da4b3473b44d0cb451f6b56f5615ad9c39e3c4eca03f AS api-build
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

FROM python:3.13.13-slim-bookworm@sha256:355bfa66770995d7e9a0da4b3473b44d0cb451f6b56f5615ad9c39e3c4eca03f AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SUPPORTPILOT_STATIC_DIR=/app/static
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends espeak-ng=1.51+dfsg-10+deb12u2 \
    && chmod a-s /usr/bin/mount /usr/bin/umount \
    && apt-get purge -y libsqlite3-0 \
    && find /usr/local/lib/python3.13/lib-dynload -maxdepth 1 -name '_sqlite3*.so' -delete \
    && rm -rf /var/lib/apt/lists/*
COPY --from=api-build /app/.venv /app/.venv
COPY --from=web /build/out /app/static
COPY apps/api/supportpilot /app/supportpilot
COPY migrations /app/migrations
COPY fixtures/m3 /app/fixtures/m3
COPY fixtures/m4/accounts.json /app/fixtures/m4/accounts.json
USER 10001
CMD ["/app/.venv/bin/python", "-m", "supportpilot.release"]
