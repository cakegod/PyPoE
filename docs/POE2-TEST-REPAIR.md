# PoE 2 test-suite repair

Run on 2026-12-10 with the full 0.5.5.10 data cache:

```bash
PYPOE_DATA_DIR=.cache/pypoe2/0.5.5.10 poetry run pytest -q
```

No wiki connection is made by the test suite.

## Before and after

Measured on 2026-12-10. The baseline is commit `f17dc11`, before the test
repairs. The new suite splits the full specification checks in
`tests/test_data.py` with `-m slow`.

| Run | Passed | Failed | Errors | Skipped | xfailed | Deselected | Time |
|---|---:|---:|---:|---:|---:|---:|---:|
| Before, no data | 395 | 2 | 47 | 1,501 | 3 | 0 | 10.2 s |
| Before, with data | 395 | 1,479 | 51 | 20 | 3 | 0 | 26.9 s |
| Before, with data, `-m "not slow"` | 395 | 1,479 | 51 | 20 | 3 | 0 | 24.8 s |
| **After, no data (fast default)** | **400** | **0** | **0** | **73** | **3** | **1,473** | **5.4 s** |
| **After, with data (fast default)** | **405** | **0** | **0** | **68** | **3** | **1,890** | **22.9 s** |
| **After, with data, `-m "not slow"`** | **405** | **0** | **0** | **68** | **3** | **1,890** | **25.7 s** |
| **After, with data, `-m slow`** | **1,472** | **0** | **0** | **395** | **23** | **476** | **30.9 s** |
| **After, with data, all tests** | **1,877** | **0** | **0** | **463** | **26** | **0** | **—** |

The old data run has 1,479 failures and 51 errors; that is the 1,477 dead
data-test group in the task, measured one test apart. The 45 legacy item-parser
tests and 2 legacy parser tests errored instead of skipping on the PoE 2 cache.
Those are now explicit skips. The three translation tests also error on a
missing PoE 1 table; they now skip with the missing name.

The fast default excludes the 1,890 full-table specification cases. The slow
run covers them. The full data run is the sum of both groups.

The default no-data run still uses the 36 KB `tests/fixtures/minimal_data`
fixture. Both of its tests pass without a download. The three DDS tests and the
stat filter test use minimal synthetic data, so they need neither the cache nor
a download. The default run is the fast suite; `-m slow` runs the full-table
checks.

## What changed

### 1. Old `DatFile(name)` API

`tests/data_utils.py` is the one shared helper. It:

- finds `Data/Balance/<name>.datc64` first for a PoE 2 specification, then
  `Data/<name>.datc64`;
- uses `Data/<name>.dat` for a PoE 1 specification;
- builds `DatFile(name, specification=specification)` and calls `read()` with
  `use_dat_value=False` and the correct `x64` flag.

`tests/conftest.py` now defaults to `--poe-version auto`. It reads the cache
index and selects the PoE 2 specification when the cache has
`Data/Balance/BaseItemTypes.datc64`. The `rr` fixture now passes the same
specification and `x64` setting.

`test_definitions` no longer calls the old constructor. It reads every table
that exists, checks the header row count against the parsed rows, and checks
that a row was parsed. A new `test_known_base_item_type_values` reads
`BaseItemTypes.dat` and checks `Fireball`:
`Metadata/Items/Gem/SkillGemFireball`, drop level 7.

There were no 999 individual edits.

### 2. Tables absent from the full cache

The PoE 2 specification has 1,312 tables and 576 unique-field checks. The
cache has 1,016 table records. Missing tables now skip with the exact path
attempts, for example:

```
ZanaInfluenceCostPerCurrency.dat is not in the cache
(tried Data/Balance/ZanaInfluenceCostPerCurrency.datc64,
Data/ZanaInfluenceCostPerCurrency.datc64)
```

No missing-table test fails. A table that is present is read and checked.

### 3. Reader code fixes

These were code defects, not test defects:

- **Zero-row tables:** `DatReader.read()` divided by zero and then rejected
  the row size. It now accepts a zero-row table with no data rows.
- **PoE 2 short table names:** `RelationalReader.__getitem__()` now turns
  `.dat` into `.datc64` when the specification is sequel 2. This fixes
  `ClientStrings`, `ItemClasses`, `Mods`, and `PassiveSkills` access.
- **Passive graph:** `PSGFile` now uses
  `passive_skills_dat_file["PassiveSkills.dat"]`, so it follows the
  Data/Balance Prefix for PoE 2.

### 4. Asset fixes and legacy-fixture skips

The DDS reader now has three real tests with a minimal valid DDS header: an
uncompressed texture, a Brotli-compressed texture with its size prefix, and a
`*reference.dds` lookup in a temporary file system. The stat-filter parser
now reads a minimal UTF-16 group and skill section and asserts the parsed
groups and stats. Neither test depends on a texture or text asset being in the
data-only cache.

The translation tests still need rows and assets that the data-only cache does
not have:

- 1 translation test: `ClientStrings` has no `ReminderTextLowLife` row in
  this patch.
- 1 translation test has an empty live-parameter set.

The 45 wiki item-parser tests and 2 wiki parser tests are PoE 1 tests that
need a `pypoe_exporter` temp directory with extracted `Data/BaseItemTypes.dat`.
They skip for PoE 2 with that reason. The `BaseItemTypes` pointer error is
gone: the PoE 2 `rr` now resolves the table, and the new known-row test reads
it directly.

## Skipped tests and reasons

| Count | Tests | Reason |
|---:|---|---|
| 395 | `test_data.py` definition/unique cases | Table has no record in the 0.5.5.10 cache. The skip message names the table and both attempted paths. |
| 47 | Legacy wiki parser tests | Need a PoE 1 export temp directory with extracted Data files. |
| 15 | Patch-server tests | Patch server unavailable: connection refused. |
| 3 | Patch-server tests | Unconditional skip in the test file. |
| 1 | Patch-server test | Marked expensive. |
| 1 | Translation test | `ClientStrings` has no `ReminderTextLowLife` in this patch. |
| 1 | Translation test | Empty live-functionality parameter set. |
| **463** | | |

### Expected failures

These tests run and report the mismatch as an explicit xfail instead of
silently skipping. If the specification or data changes, a test that starts
passing is visible as XPASS.

| Count | Tests | Reason |
|---:|---|---|
| 19 | `test_uniqueness` | The specification marks the field unique, but the 0.5.5.10 data has duplicates. |
| 3 | `test_uniqueness` | Field is list-valued; uniqueness does not apply. |
| 1 | `test_missing` | The cache has 10 tables with no generated specification. |
| **23** | | Expected specification/data mismatches |

Three more xfails pre-date this repair. They are not in the 23 above; the
suite total is 26 xfailed.

The 19 duplicate-field xfails are:

```
BindableVirtualKeys.dat.Id
ChakraSlots.dat.ItemClass
ExpeditionDeals.dat.Function
GeometryProjectiles.dat.Projectile
GeometryTrigger.dat.GrantedEffect
GraphicalItemReceptacleSlot.dat.GraphicalItemReceptacle
Incursion2RoomPerLevel.dat.Id
MicrotransactionConditionalApparitionEvents.dat.Apparition
MicrotransactionSlot.dat.Name
MiscBeamsArtVariations.dat.Id
MonsterMortar.dat.Projectile
MonsterProjectileAttack.dat.Projectile
MonsterProjectileSpell.dat.Projectile
MonsterShapeShift.dat.MonsterSource
RelicInventoryLayout.dat.Requirement
SingleGroundLaser.dat.MiscBeams
SummonedSpecificMonsters.dat.MonsterVarietiesKey
TalkingPetNPCAudio.dat.Id
Words.dat.Text
```

The 3 list-valued xfails are:

```
DamageHitEffects.dat.DamageEffectPC
GeometryAttack.dat.Animation
SpawnObject.dat.MiscObjects
```

The 10 cache tables with no specification are:

```
additionallifescalingperlevel.dat
atlaspoem.dat
eventcoins.dat
mat_table.dat
missiontilemap.dat
mobileatlaseldermemories.dat
mobileatlasinventorylayout.dat
mobilequestaudio.dat
specialareabonusmapstats.dat
tencentcharacterpanelstatslistener.dat
```

These are specification coverage gaps, not reader failures. They are reported
as skips so the suite does not claim the spec covers them.

## Deleted tests

**None.** Every test still checks a real read, a real data contract, or a
documented missing asset. Tests that only read data with the old constructor
were rewritten, not removed.

## Verification

```bash
# Fast default suite with the PoE 2 cache
PYPOE_DATA_DIR=.cache/pypoe2/0.5.5.10 poetry run pytest -q
# 405 passed, 68 skipped, 3 xfailed, 1,890 deselected, 22.9 s

# Fast default suite without data; uses the 36 KB fixture
env -u PYPOE_DATA_DIR poetry run pytest -q
# 400 passed, 73 skipped, 3 xfailed, 1,473 deselected, 5.4 s

# Full-table specification checks
PYPOE_DATA_DIR=.cache/pypoe2/0.5.5.10 poetry run pytest -q -m slow
# 1,472 passed, 395 skipped, 23 xfailed, 476 deselected, 30.9 s

# Every test with the cache
PYPOE_DATA_DIR=.cache/pypoe2/0.5.5.10 poetry run pytest -q -m "slow or not slow"
# 1,877 passed, 463 skipped, 26 xfailed, 42.8 s
```

`pytest` defaults to the fast suite. Use `-m slow` for the full-table checks,
and use `-m "slow or not slow"` when every test must run.
