# Native Blood build targets.

.PHONY: setup build check lint test golden all clean

setup:
	tools/blood/setup-toolchain.sh

build:
	(cd blood && ../tools/blood/blood build --release)

check:
	tools/blood/blood check --all-errors
	(cd blood && ../tools/blood/blood check --all-errors)

lint:
	tools/blood/blood lint
	(cd blood && ../tools/blood/blood lint)

test:
	(cd blood && ../tools/blood/blood test)

golden:
	tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood

all:
	tools/blood/ci.sh all

clean:
	rm -f blood/pypoe_blood
