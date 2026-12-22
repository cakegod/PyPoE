# Native Linux build. Python remains the schema generator and test reference.
CACHE := $(CURDIR)/.cache/goose
export UV_CACHE_DIR := $(CACHE)/uv
export UV_PYTHON_INSTALL_DIR := $(CACHE)/python
export TMPDIR := $(CACHE)/tmp
export XDG_CACHE_HOME := $(CACHE)/xdg

.PHONY: build setup prepare run check format test clean

build: prepare
	tools/goose build goose/main.goose --offline -o .cache/goose/pypoe

setup:
	tools/goose install
	uv sync --locked --all-extras

prepare:
	@test -x .venv/bin/python || { echo 'Run make setup first' >&2; exit 1; }
	tools/goose version
	bash tools/ci/goose-schema.sh
	bash tools/ci/goose-codec.sh
	bash tools/ci/goose-parquet.sh

ARGS ?= --help
run: build
	.cache/goose/pypoe $(ARGS)

check: prepare
	tools/goose format --check goose
	tools/goose check goose/main.goose --offline

format:
	tools/goose format goose

test: check build
	bash tools/ci/goose-tests.sh

clean:
	rm -f .cache/goose/pypoe .cache/goose/pypoe-parquet.so $(patsubst goose/tests/%.goose,.cache/goose/%,$(wildcard goose/tests/*.goose))
