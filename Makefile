# Native Linux build. Only the optional reference target needs Python.
CACHE := $(CURDIR)/.cache/goose
FRAMEWORK := $(CACHE)/goose-test
LINTER := tools/vendor/goose-lint
export UV_CACHE_DIR := $(CACHE)/uv
export UV_PYTHON_INSTALL_DIR := $(CACHE)/python
export TMPDIR := $(CACHE)/tmp
export XDG_CACHE_HOME := $(CACHE)/xdg

.PHONY: build setup reference prepare run check format test clean

build: prepare
	tools/goose build goose/main.goose --offline -o .cache/goose/pypoe

.PHONY: package-native
package-native: build
	bash tools/ci/goose-package.sh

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
	tools/goose-test --version >/dev/null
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
	@status=0; tools/goose format --check goose tools/analysis || status=1; \
	suites=$$(find goose tools -name '*.test.goose' -print | LC_ALL=C sort); \
	for program in goose/main.goose goose/bench/*.goose $(wildcard goose/*/cli/main.goose) $$suites goose/tests/support/*.goose; do \
	    echo "Checking $$program"; \
	    if [[ $$program == *.test.goose ]]; then tools/goose-test check "$$program" || status=1; \
	    else tools/goose check "$$program" --offline || status=1; fi; \
	done; exit $$status

format:
	tools/goose format goose tools/analysis

test: check build
	bash tools/ci/goose-tests.sh

clean:
	rm -f .cache/goose/goose-lint $(LINTER)/.cache/goose/goose-lint $(LINTER)/.cache/goose/tests .cache/goose/pypoe .cache/goose/arguments .cache/goose/pypoe-parquet.so $(patsubst goose/tests/%.test.goose,.cache/goose/%,$(wildcard goose/tests/*.test.goose))
