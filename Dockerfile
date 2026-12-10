FROM python:3.11.14-slim-bookworm AS base

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONFAULTHANDLER=1 \
    PYTHONUNBUFFERED=1

FROM base AS builder

WORKDIR /builder

COPY pyproject.toml poetry.lock ./

RUN python -m pip install --no-cache-dir 'poetry==2.2.1' \
    && python -m venv /venv \
    && VIRTUAL_ENV=/venv PATH="/venv/bin:$PATH" poetry install --only main --no-root --no-interaction

COPY README.md LICENSE ./
COPY PyPoE ./PyPoE
RUN poetry build --format wheel \
    && /venv/bin/python -m pip install --no-deps --no-cache-dir dist/*.whl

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
