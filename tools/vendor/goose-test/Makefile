.PHONY: setup test check bench
setup:
	tools/goose install
check:
	tools/goose format --check discover.goose testing process examples tests
	tools/goose check discover.goose --offline
test: check
	bash tests/check.sh
	bash tests/portable.sh
	bash tests/hostile.sh
	bash tests/cache.sh
	bash tests/feedback.sh
bench:
	tools/goose build benchmarks/assertions.goose --offline -o .cache/goose/assertions
	@for mode in raw assert generated; do .cache/goose/assertions $$mode || exit 1; done
	bash benchmarks/runner.sh
