GOOSE := tools/goose
BIN := .cache/goose/goose-lint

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
	$(GOOSE) run tests/rules.goose --offline --debug
	$(GOOSE) build tests/rules.goose --offline -o .cache/goose/tests
	.cache/goose/tests
	bash tests/cli.sh $(BIN)
	bash tests/compiler.sh $(BIN)
	bash tests/ui.sh $(BIN)
