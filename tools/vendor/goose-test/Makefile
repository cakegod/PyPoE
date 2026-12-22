.PHONY: setup test check bench
setup:
	tools/goose install
check:
	tools/goose format --check discover.goose testing process examples tests
	tools/goose check discover.goose --offline
test: check
	bash tests/check.sh
bench:
	tools/goose build benchmarks/assertions.goose --offline -o .cache/goose/assertions
	@for mode in raw assert cases; do .cache/goose/assertions $$mode || exit 1; done
