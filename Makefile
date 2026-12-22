# Native Linux build. Only the optional reference target needs Python.
CACHE := $(CURDIR)/.cache/goose
FRAMEWORK := tools/vendor/goose-test
LINTER := tools/vendor/goose-lint
export UV_CACHE_DIR := $(CACHE)/uv
export UV_PYTHON_INSTALL_DIR := $(CACHE)/python
export TMPDIR := $(CACHE)/tmp
export XDG_CACHE_HOME := $(CACHE)/xdg

.PHONY: build setup reference prepare run check format test clean

build: prepare
	tools/goose build goose/main.goose --offline -o .cache/goose/pypoe

setup:
	tools/goose install
	$(MAKE) build-lint

.PHONY: build-lint lint test-lint test-framework verify
build-lint:
	tools/goose build $(LINTER)/main.goose --offline -o .cache/goose/goose-lint

lint: build-lint
	.cache/goose/goose-lint --deny-warnings goose

test-lint:
	compiler=$$(tools/goose compiler-path) && $(MAKE) -C $(LINTER) GOOSE_BIN="$$compiler" test

test-framework:
	compiler=$$(tools/goose compiler-path) && $(MAKE) -C $(FRAMEWORK) GOOSE_BIN="$$compiler" test

verify: lint test-lint test-framework test

reference:
	uv sync --locked --all-extras

prepare:
	tools/goose version
	bash tools/ci/goose-codec.sh
	bash tools/ci/goose-parquet.sh

ARGS ?= --help
run: build
	.cache/goose/pypoe $(ARGS)

check: prepare
	@status=0; tools/goose format --check goose || status=1; \
	for program in goose/main.goose goose/bench/*.goose goose/tests/*.goose; do \
	    echo "Checking $$program"; \
	    if grep -q '^import testing from' "$$program"; then tools/goose-test check "$$program" || status=1; \
	    else tools/goose check "$$program" --offline || status=1; fi; \
	done; exit $$status

format:
	tools/goose format goose

test: check build
	bash tools/ci/goose-tests.sh

clean:
	rm -f .cache/goose/goose-lint $(LINTER)/.cache/goose/goose-lint $(LINTER)/.cache/goose/tests .cache/goose/pypoe .cache/goose/pypoe-parquet.so $(patsubst goose/tests/%.goose,.cache/goose/%,$(wildcard goose/tests/*.goose))

# Opt-in red contracts. Fail on differences; never mark these as passing via xfail.
.PHONY: parity
parity: build
	tools/goose build goose/tests/arguments.goose --offline -o .cache/goose/arguments
	tools/goose build goose/tests/replay.goose --offline -o .cache/goose/replay
	@status=0; for name in $$(cut -f1 goose/tests/fixtures/replay/parity.tsv | sort -u); do \
	    PYPOE_REPLAY="$$name" PYPOE_PARITY=1 bash tools/ci/goose-cli-tests.sh .cache/goose/replay || status=1; \
	done; exit $$status
