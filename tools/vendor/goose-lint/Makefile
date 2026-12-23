GOOSE := tools/goose
BIN := .cache/goose/goose-lint
ifneq ($(GOOSE_BIN),)
export GOOSE_BIN
else
export GOOSE_BIN := $(shell $(abspath ../../..)/tools/goose compiler-path)
endif

.PHONY: build setup check test hooks
build:
	$(GOOSE) build main.goose --offline -o $(BIN)
setup:
	$(GOOSE) install
hooks:
	git config --local core.hooksPath .githooks
check:
	$(GOOSE) format --check main.goose diagnostics.goose lint tests
	bash tools/check-all
test: check build
	$(GOOSE) run tests/facts.goose --offline --debug
	$(GOOSE) build tests/facts.goose --offline -o .cache/goose/facts
	.cache/goose/facts
	$(GOOSE) run tests/rules.goose --offline --debug
	$(GOOSE) build tests/rules.goose --offline -o .cache/goose/tests
	.cache/goose/tests
	bash tests/rules_compile.sh
	bash tests/unary_minus_probe.sh $(BIN)
	bash tests/type_matrix.sh $(BIN)
	bash tests/cli.sh $(BIN)
	bash tests/push_loop_output.sh
	bash tests/compiler.sh $(BIN)
	bash tests/ui.sh $(BIN)
