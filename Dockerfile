FROM ghcr.io/astral-sh/uv:0.13.14 AS uv
FROM python:3.15.2-slim-trixie AS base

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONFAULTHANDLER=1 \
    PYTHONUNBUFFERED=1

FROM base AS builder

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy
WORKDIR /builder

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY README.md LICENSE ./
COPY PyPoE ./PyPoE
RUN uv sync --locked --no-dev --no-editable

FROM base AS final

ENV PATH="/venv/bin:${PATH}" \
    VIRTUAL_ENV=/venv

COPY --from=builder /venv /venv

WORKDIR /pypoe

COPY export.bash ./
COPY tools/legacy/export.bash ./tools/legacy/export.bash
RUN mkdir ./out ./temp \
    && pypoe_exporter config set out_dir ./out \
    && pypoe_exporter config set temp_dir ./temp \
    && pypoe_exporter setup perform
