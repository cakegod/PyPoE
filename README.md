# PyPoE

Create Path of Exile wiki infoboxes, look up items and gems, or export game
tables for either Path of Exile game. The guided exporter saves a text file on
your computer. **It never publishes a wiki edit.** This branch contains the
native Blood implementation only.

## Build the Blood CLI (Linux x86-64)

The Blood port uses the pinned `0.0.30` toolchain. Install the build
prerequisites. On Ubuntu, for example:

```sh
sudo apt install git build-essential curl clang lld libicu-dev libbrotli-dev libssl-dev libevent-dev libcurl4-openssl-dev libpcre2-dev
```

From a fresh checkout:

```sh
git clone --branch refactor/blood https://github.com/cakegod/PyPoE.git
cd PyPoE
tools/blood/setup-toolchain.sh
cd blood
../tools/blood/blood build --release
../pypoe_blood --offline unique find hail
```

The example prints `Spinehail` and `Widowhail` without downloading game data.
Setup resolves the pinned Blood `0.0.30` toolchain, Clang/lld 18, FFI headers
and libraries, and builds the workspace wrappers under `tools/blood/`. Setup
and the first build need internet access and a cold cache.

Run the standard checks from the repository root:

```sh
tools/blood/ci.sh check
tools/blood/ci.sh lint
tools/blood/ci.sh test
tools/blood/ci.sh build
tools/blood/ci.sh golden
```

- `blood check --all-errors` type-checks the package.
- `blood lint --format=compact` enforces zero lint findings without suppressions.
- `blood test` runs the native tests.
- `blood build --release` produces `blood/pypoe_blood`.
- The golden oracle verifies stored CLI outputs for fixture and real-data cases
  under `blood/data/tests/golden/`.

See the [Blood port report](docs/blood-port-report.md) for evidence, tooling
and measured results.

## Review a draft

Compare the values with the game. In the wiki source editor, merge only
the infobox fields you checked. Keep the article text, links and editor notes.
Choose **Show preview** to check the result before saving anything on the wiki.

## Credits

[OmegaK2](https://github.com/OmegaK2/PyPoE) created PyPoE.
[brather1ng](https://github.com/brather1ng/RePoE) and the community wiki
maintained subsequent forks. Thanks to Chriskang for VisualGGPK2 and to
chuanhsing of [PoEDB](https://poedb.tw/) for help interpreting schema values
and monster stats. Path of Exile and its game assets belong to
[Grinding Gear Games](https://www.grindinggear.com/).
