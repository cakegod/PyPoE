#!/usr/bin/env python3
"""Blood vs Goose vs Python differential runner over the real CLI surface.

Generates synthetic DAT fixture roots from the checked-in Blood schema
(blood/data/schema.tsv), then runs the same command lines through the built
Blood CLI, the built Goose CLI and the Python oracle.  Reports exact output /
file-tree matches and every difference.

Usage:
    python3 tools/blood/differential.py [--write docs/blood-differential.md]
                                        [--blood PATH] [--goose PATH]

Exit status is 0 when every case matches and 1 when any case differs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLOOD = ROOT / "blood" / "pypoe_blood"
GOOSE = ROOT / ".cache" / "goose" / "pypoe"
PYTHON = ROOT / ".venv" / "bin" / "python"
FIXTURE_ROOT = ROOT / ".cache" / "blood-differential"
MINIMAL = ROOT / "tests" / "fixtures" / "minimal_data"
G2_PATCH = "1.0.0.5.2"
G2_CATALOG_PATCH = "1.0.1.1"
G1_PATCH = "3.30.0.9"

# ---------------------------------------------------------------------------
# Synthetic DAT writer
# ---------------------------------------------------------------------------

SCALAR_SIZE = {
    "byte": 1, "ubyte": 1, "bool": 1,
    "short": 2, "ushort": 2,
    "int": 4, "uint": 4, "float": 4,
    "double": 8, "long": 8, "ulong": 8,
    "ref|int": 8, "ref|string": 8, "ref|generic": 8, "ref|self": 8,
    "ref|out": 16,
}


def _version_tuple(text: str) -> tuple[int, ...]:
    if not text:
        return ()
    return tuple(int(part) for part in text.split(".") if part.isdigit())


def _at_least(patch: str, version: str) -> bool:
    a = _version_tuple(patch)
    b = _version_tuple(version)
    for i in range(len(b)):
        if i >= len(a):
            return False
        if a[i] < b[i]:
            return False
        if a[i] > b[i]:
            return True
    return True


class Schema:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str, str], str] = {}
        path = ROOT / "blood" / "data" / "schema.tsv"
        for line in path.read_text().splitlines():
            parts = line.split("\t")
            if len(parts) < 4:
                continue
            game, version, table = parts[0], parts[1], parts[2]
            self.rows[(game, version, table)] = "\t".join(parts[3:])

    def description(self, game: int, patch: str, table: str) -> str:
        chosen: tuple[int, ...] | None = None
        desc: str | None = None
        for (g, version, name), value in self.rows.items():
            if g != str(game) or name != table:
                continue
            if not _at_least(patch, version):
                continue
            key = _version_tuple(version)
            if chosen is None or key >= chosen:
                chosen = key
                desc = value
        if desc is None:
            raise KeyError(f"no schema for game {game} patch {patch} table {table}")
        return desc

    def columns(self, game: int, patch: str, table: str) -> list[tuple[str, str, int]]:
        """Return (name, raw kind, byte offset) for every schema column."""
        desc = self.description(game, patch, table)
        out: list[tuple[str, str, int]] = []
        offset = 0
        for token in desc.split(" "):
            if not token:
                continue
            if ":" not in token:
                raise ValueError(f"bad schema token {token!r} in {table}")
            name, kind = token.split(":", 1)
            if kind.startswith("ref|list|"):
                inner = kind[len("ref|list|"):]
                size = SCALAR_SIZE[inner]
                width = 16
            else:
                size = SCALAR_SIZE[kind]
                width = size
            out.append((name, kind, offset))
            offset += width if kind.startswith("ref|list|") else size
        return out

    def width(self, game: int, patch: str, table: str) -> int:
        cols = self.columns(game, patch, table)
        if not cols:
            return 0
        # recompute offsets with widths
        offset = 0
        for name, kind, _ in cols:
            offset += 16 if kind.startswith("ref|list|") else SCALAR_SIZE[kind]
        return offset


def build_dat(schema: Schema, game: int, patch: str, table: str,
              rows: list[dict[str, object]]) -> bytes:
    cols = schema.columns(game, patch, table)
    width = 0
    offsets: dict[str, tuple[str, int, int]] = {}
    for name, kind, _ in cols:
        if kind.startswith("ref|list|"):
            size = 16
            elem = SCALAR_SIZE[kind[len("ref|list|"):]]
        else:
            elem = SCALAR_SIZE[kind]
            size = elem
        offsets[name] = (kind, width, elem)
        width += size
    data = bytearray(struct.pack("<I", len(rows)))
    data.extend(b"\x00" * (width * len(rows)))
    tail = bytearray()

    def put(at: int, value: int, size: int) -> None:
        raw = value.to_bytes(size, "little", signed=False)
        data[at:at + size] = raw

    for row_index, row in enumerate(rows):
        row_start = 4 + row_index * width
        # Every string column must have a valid pointer, even when the row
        # dictionary omits it. Goose validates every string cell it reads and
        # treats a null string pointer as an invalid table.
        for col_name, kind, _ in cols:
            if col_name in row:
                continue
            if kind == "ref|string":
                row = dict(row)
                row[col_name] = ""
            elif kind == "ref|out":
                row = dict(row)
                row[col_name] = -1
        for name, value in row.items():
            if name not in offsets:
                continue
            kind, off, elem = offsets[name]
            at = row_start + off
            if kind.startswith("ref|list|"):
                values = list(value)  # type: ignore[arg-type]
                put(at, len(values), 8)
                pointer = 8 + len(tail)
                put(at + 8, pointer, 8)
                for item in values:
                    slot = len(tail)
                    tail.extend(b"\x00" * elem)
                    tail[slot:slot + 8] = int(item).to_bytes(8, "little", signed=True)
            elif kind == "ref|string":
                pointer = 8 + len(tail)
                put(at, pointer, 8)
                encoded = str(value).encode("utf-16le")
                tail.extend(encoded)
                tail.extend(b"\x00\x00\x00\x00")
            elif kind in ("float", "double"):
                fmt = "<f" if kind == "float" else "<d"
                data[at:at + elem] = struct.pack(fmt, float(value))
            else:
                size = elem
                put(at, int(value) & ((1 << (8 * size)) - 1), size)

    data.extend(b"\xbb" * 8)
    data.extend(tail)
    data.extend(b"\x00" * 4)
    return bytes(data)


def write_table(schema: Schema, root: Path, game: int, patch: str, table: str,
                rows: list[dict[str, object]]) -> None:
    raw = build_dat(schema, game, patch, table, rows)
    if game == 1:
        targets = [root / "Data" / f"{table}.datc64"]
    else:
        targets = [
            root / "Data" / "Balance" / f"{table}.datc64",
            root / "Data" / f"{table}.datc64",
        ]
    for target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)


# ---------------------------------------------------------------------------
# Fixture roots
# ---------------------------------------------------------------------------

ROUTE_G2_ROWS: dict[str, list[dict[str, object]]] = {
    "ItemClasses": [
        {"Id": "Bow", "Name": "Bow"},
    ],
    "BaseItemTypes": [
        {
            "Id": "Metadata/Items/Weapons/Bows/BowTest",
            "ItemClass": 0, "Width": 2, "Height": 3,
            "Name": "Test Bow", "DropLevel": 1,
        },
    ],
    "Mods": [
        {
            "Id": "ModFire", "Name": "Fire Damage",
            "Domain": 1, "GenerationType": 1, "Level": 1, "MaxLevel": 100,
            "GameMode": 1, "Stat1": 0, "Stat1Min": 10, "Stat1Max": 20,
        },
    ],
    "Stats": [
        {"Id": "fire_damage", "IsPublic": 1},
    ],
    "PassiveSkills": [
        {
            "Id": "passive_fire", "Name": "Fire Node",
            "Icon_DDSFile": "Art/2DArt/SkillIcons/passives/fire.dds",
            "Stats": [0], "Stat1Value": 10,
        },
    ],
    "AlternatePassiveSkills": [],
    "MonsterVarieties": [
        {
            "Id": "Metadata/Monsters/Goblin", "Name": "Goblin",
            "MonsterType": 0, "MonsterCategory": 0, "MovementSpeed": 100, "ObjectSize": 1,
            "MinimumAttackDistance": 0, "MaximumAttackDistance": 0,
        },
    ],
    "MonsterTypes": [
        {"Id": "MonsterType1"},
    ],
    "Ascendancy": [
        {"Id": "Deadeye", "Name": "Deadeye", "FlavourText": "A marksman", "Disabled": 0},
    ],
    "Tags": [
        {"Id": "TagFire", "DisplayString": "Fire"},
    ],
    "WorldAreas": [
        {"Id": "G1_1", "Name": "The Coast", "FlavourText": "A coast"},
    ],
    "MapPins": [
        {"Id": "Pin1", "WorldArea": 0, "WorldAreasKeys": [0],
         "Name": "The Coast", "FlavourText": "A coast"},
    ],
    "EndgameMaps": [
        {"WorldArea": 0, "FlavourText": "A coast"},
    ],
    "MonsterCategories": [
        {"Id": "Undead", "Name": "Undead", "Icon": ""},
    ],
    "QuestFlags": [],
    "PassiveSkillTrees": [],
    "AtlasPassiveSkillSubTrees": [],
    "SkillGems": [],
    "GemEffects": [],
    "GrantedEffects": [],
    "BuffTemplates": [],
    "BuffDefinitions": [],
    "AlternateTreeVersions": [],
    "KeywordPopups": [{"Id": "Hit", "Term": "Hit", "Definition": "Hit description"}],
    "Characters": [],
    "ClassPassiveSkillOverrides": [],
    "AscendancyPassiveSkillOverrides": [],
    "PassiveSkillVariants": [],
    "MinimapIcons": [{"Id": "Icon1"}],
    "DefaultMonsterStats": [],
    "MonsterResistances": [],
    "MonsterMapDifficulty": [],
    "MonsterMapBossDifficulty": [],
    "MagicMonsterLifeScalingPerLevel": [],
    "RareMonsterLifeScalingPerLevel": [],
    "MonsterPacks": [],
    "MonsterPackEntries": [],
    "GemTags": [{"Id": "spell", "Name": "Spell"}],
    "ClientStrings": [{"Id": "ItemDescriptionSkillGem", "Text": "Right click"}],
    "MapSeries": [
        {"Id": "Map", "Name": "Standard"},
        {"Id": "Map2", "Name": "Hard Mode"},
    ],
}

ROUTE_G1_ROWS: dict[str, list[dict[str, object]]] = {
    "ItemClasses": [
        {"Id": "Bow", "Name": "Bow"},
    ],
    "BaseItemTypes": [
        {
            "Id": "Metadata/Items/Weapons/Bows/BowTest",
            "ItemClass": 0, "Width": 2, "Height": 3,
            "Name": "Test Bow", "DropLevel": 1,
        },
    ],
    "MapSeries": [
        {"Id": "Map", "Name": "Standard"},
        {"Id": "Map2", "Name": "Hard Mode"},
    ],
    "Mods": [
        {"Id": "ModA", "Name": "Map Mod"},
    ],
    "MonsterVarieties": [
        {"Id": "Metadata/Monsters/Architect", "Name": "Architect"},
    ],
    "IncursionRooms": [
        {
            "Id": "QueensChambersI", "Name": "Royal Room",
            "Description": "Line1\nLine2", "FlavourText": "Flavour",
            "Tier": 1, "RoomUpgrade_IncursionRoomsKey": -1,
        },
    ],
    "IncursionArchitect": [
        {"MonsterVarietiesKey": 0, "MinLevel": 1},
    ],
    "GrantedEffects": [
        {
            "Id": "FireballPlayer", "ActiveSkill": 0, "Attribute": 3,
            "CastTime": 1000, "StatSet1": -1,
        },
    ],
    "ActiveSkills": [
        {
            "Id": "FireballPlayer", "DisplayedName": "Fireball",
            "Description": "Hurls a fiery ball",
        },
    ],
    "PassiveSkillMasteryGroups": [
        {"Id": "fire_mastery", "Art": 0},
    ],
    "PassiveSkills": [
        {"Id": "PassiveFireMastery", "Name": "Fire Mastery", "MasteryGroup": 0},
    ],
    "PassiveSkillMasteryArt": [
        {"Id": "ArtFire", "InactiveIcon": "Art/2DArt/Mastery/fire.dds"},
    ],
    "PassiveSkillMasteryEffects": [
        {"Id": "EffectFire"},
    ],
}

GEM_ROWS: dict[str, list[dict[str, object]]] = {
    "ItemClasses": [
        {"Id": "Active Skill Gem", "Name": "Active Skill Gem"},
    ],
    "BaseItemTypes": [
        {
            "Id": "Metadata/Items/Gems/SkillGemFireball", "Name": "Fireball",
            "ItemClass": 0, "Width": 1, "Height": 1, "DropLevel": 1,
            "ItemVisualIdentity": 0,
        },
    ],
    "ItemVisualIdentity": [
        {"Id": "GemFireball", "DDSFile": "Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/GemHoverImage/GemHoverImageFireball.dds"},
    ],
    "SupportGems": [],
    "SupportGemFamily": [],
    "UncutGemTiers": [],
    "GrantedEffectLabels": [],
    "Projectiles": [],
    "ActiveSkillType": [],
    "MinionType": [],
    "MonsterVarieties": [],
    "KeywordPopups": [],
    "GrantedEffectQualityStats": [],
    "CostTypes": [],
    "SkillGems": [
        {
            "BaseItemType": 0, "GemEffects": [0], "ItemExperienceType": 0,
            "CraftingLevel": 1, "StrengthRequirementPercent": 0,
            "DexterityRequirementPercent": 0, "IntelligenceRequirementPercent": 0,
        },
    ],
    "GemEffects": [
        {
            "Id": "FireballPlayer", "Name": "Fireball",
            "GrantedEffect": 0, "IsSupport": 0,
        },
    ],
    "GrantedEffects": [
        {
            "Id": "FireballPlayer", "ActiveSkill": 0, "StatSet": 0,
            "IsSupport": 0,
        },
    ],
    "ActiveSkills": [
        {
            "Id": "FireballPlayer",
            "StatDescription": "gem_stat_descriptions.csd",
            "WeaponRequirements": 0,
        },
    ],
    "ActiveSkillWeaponRequirement": [
        {"Id": "Any", "WieldableClasses": [0], "String": -1},
    ],
    "WieldableClasses": [
        {"ItemClass": 0},
    ],
    "ItemClassCategories": [
        {"Id": "Bow", "Text": "Bow"},
    ],
    "GrantedEffectStatSets": [
        {"Id": "Fireball", "Label": 0},
    ],
    "GrantedEffectStatSetsPerLevel": [
        {
            "StatSet": 0, "GemLevel": 1, "BaseMultiplier": 10000,
            "SpellCritChance": 500, "AttackCritChance": 500,
        },
    ],
    "GrantedEffectsPerLevel": [
        {
            "GrantedEffect": 0, "Level": 1, "CostMultiplier": 100,
            "StoredUses": 1, "Cooldown": 500,
        },
    ],
    "ItemExperienceTypes": [
        {"Id": "GemProgressionSingleLevel"},
    ],
    "ItemExperiencePerLevel": [
        {"ItemExperienceType": 0, "ItemCurrentLevel": 1, "Level": 1},
    ],
    "Stats": [
        {"Id": "base_fire_damage", "IsPublic": 1},
    ],
    "GemTags": [
        {"Id": "spell"},
    ],
    "ClientStrings": [
        {"Id": "ItemDescriptionSkillGem", "Text": "Right click"},
    ],
}

CATALOG_ROWS: dict[str, list[dict[str, object]]] = {
    "RogueExileVisualArmourOverride": [
        {"RogueExile": 0, "Slot": 0, "Visual": 0},
    ],
}


def storage_key(path: str) -> int:
    data = path.lower().encode("utf-8")
    mask = (1 << 64) - 1
    mix = 0xC6A4A7935BD1E995
    h = (mix * len(data)) & mask
    pos = 0
    while pos + 8 <= len(data):
        word = (int.from_bytes(data[pos:pos + 8], "little") * mix) & mask
        h = ((h ^ (((word ^ (word >> 47)) * mix) & mask)) * mix) & mask
        pos += 8
    if pos < len(data):
        for i, b in enumerate(data[pos:]):
            h ^= b << (8 * i)
        h = (h * mix) & mask
    h = ((h ^ (h >> 47)) * mix) & mask
    return (h ^ (h >> 47)) & mask


def bundle_frame(data: bytes, stored: bool = True) -> bytes:
    count = (len(data) + 255) // 256
    prefix = 2 if stored else 0
    packed = len(data) + prefix * count
    out = bytearray()
    for value in (len(data), packed, 48 + 4 * count, 8, 0, len(data), 0,
                  packed, 0, count, 256):
        out += struct.pack("<I", value & 0xffffffff)
    out += b"\x00" * 16
    for i in range(count):
        out += struct.pack("<I", min(256, len(data) - i * 256) + prefix)
    for i in range(count):
        if stored:
            out += bytes([0x4c, 6])
        out += data[i * 256:(i + 1) * 256]
    return bytes(out)


def write_bundle(schema: Schema, root: Path, game: int) -> None:
    files: list[tuple[str, bytes]] = []
    for path in sorted(root.rglob("*.datc64")):
        rel = path.relative_to(root).as_posix()
        files.append((rel, path.read_bytes()))
    if not files:
        return
    blob = bytearray()
    entries = []
    for rel, raw in files:
        entries.append((storage_key(rel), len(blob), len(raw)))
        blob += raw
    index = bytearray()
    index += struct.pack("<I", 1)
    index += struct.pack("<I", 4) + b"test"
    index += struct.pack("<I", 0)
    index += struct.pack("<I", len(entries))
    for key, offset, size in entries:
        index += struct.pack("<Q", key)
        index += struct.pack("<I", 0)
        index += struct.pack("<I", offset)
        index += struct.pack("<I", size)
    # Directory stream: define prefixes "data/" and "balance/", then list
    # each generated table path relative to them.
    raw_dir = bytearray()
    raw_dir += struct.pack("<I", 0)
    raw_dir += struct.pack("<I", 1) + b"data/\x00"
    raw_dir += struct.pack("<I", 1) + b"balance/\x00"
    raw_dir += struct.pack("<I", 0)
    for rel, _ in files:
        lower = rel.lower()
        prefix = "data/balance/" if lower.startswith("data/balance/") else "data/"
        code = 2 if prefix == "data/balance/" else 1
        name = lower[len(prefix):]
        raw_dir += struct.pack("<I", code) + name.encode("utf-8") + b"\x00"
    index += struct.pack("<I", 1)  # one directory stream
    index += struct.pack("<Q", 0)  # index seed / descriptor hash
    index += struct.pack("<I", 0)  # directory stream position
    index += struct.pack("<I", len(raw_dir))
    index += struct.pack("<I", 0)
    index += bundle_frame(bytes(raw_dir))
    bundles = root / "Bundles2"
    bundles.mkdir(parents=True, exist_ok=True)
    (bundles / "_.index.bin").write_bytes(bundle_frame(bytes(index)))
    (bundles / "test.bundle.bin").write_bytes(bundle_frame(bytes(blob)))


def build_fixture(schema: Schema, root: Path, game: int, patch: str,
                  tables: dict[str, list[dict[str, object]]],
                  csd: dict[str, str] | None = None, bundle: bool = False,
                  files: dict[str, str] | None = None) -> None:
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    for table, rows in tables.items():
        try:
            write_table(schema, root, game, patch, table, rows)
        except KeyError as exc:
            print(f"fixture: skipped {table}: {exc}", file=sys.stderr)
    if csd:
        csd_dir = root / "Data" / "StatDescriptions"
        csd_dir.mkdir(parents=True, exist_ok=True)
        for name, text in csd.items():
            (csd_dir / name).write_bytes(text.encode("utf-16le"))
    if files:
        for name, text in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))
    if bundle:
        write_bundle(schema, root, game)


# ---------------------------------------------------------------------------
# Comparison harness
# ---------------------------------------------------------------------------

@dataclass
class Result:
    returncode: int
    stdout: bytes
    stderr: bytes
    files: dict[str, str] = field(default_factory=dict)


def goose_env() -> dict[str, str]:
    env = os.environ.copy()
    sysroot = ROOT / ".cache" / "goose-toolchain" / "sysroot" / "usr" / "lib" / "x86_64-linux-gnu"
    env["LD_LIBRARY_PATH"] = str(sysroot) + (
        ":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else ""
    )
    for key, sub in [("GOOSE_HOME", "home"), ("TMPDIR", "tmp"), ("XDG_CACHE_HOME", "xdg")]:
        path = ROOT / ".cache" / "goose" / sub
        path.mkdir(parents=True, exist_ok=True)
        env[key] = str(path)
    return env


def strip_timings(value: object) -> object:
    if isinstance(value, dict):
        return {k: strip_timings(v) for k, v in value.items()
                if k not in ("elapsed", "duration", "seconds", "ms", "ns")}
    if isinstance(value, list):
        return [strip_timings(item) for item in value]
    return value


def comparable_bytes(item: Path, data: bytes) -> bytes:
    if item.name == "report.json":
        try:
            parsed = json.loads(data.decode("utf-8"))
            return json.dumps(strip_timings(parsed), sort_keys=True, separators=(",", ":")).encode("utf-8")
        except (ValueError, UnicodeDecodeError):
            pass
    return data


def tree_digest(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    if path.is_file():
        data = comparable_bytes(path, path.read_bytes())
        out[path.name] = f"{len(data)}:{hashlib.sha256(data).hexdigest()}"
        return out
    for item in sorted(path.rglob("*")):
        if item.is_file():
            data = comparable_bytes(item, item.read_bytes())
            rel = item.relative_to(path).as_posix()
            out[rel] = f"{len(data)}:{hashlib.sha256(data).hexdigest()}"
    return out


def run_impl(name: str, base_cmd: list[str], argv: list[str], env: dict[str, str],
             workdir: Path, watch: list[Path]) -> Result:
    # Substitute per-implementation output/config placeholders.
    outdir = workdir / "out"
    outfile = workdir / "out.dat"
    cfg = workdir / "profile.conf"
    tmpcache = workdir / "cache"
    schema_file = workdir / "schema.json"
    resolved: list[str] = []
    for arg in argv:
        arg = arg.replace("{OUT}", str(outdir))
        arg = arg.replace("{OUTFILE}", str(outfile))
        arg = arg.replace("{CFG}", str(cfg))
        arg = arg.replace("{TMPCACHE}", str(tmpcache))
        arg = arg.replace("{SCHEMA}", str(schema_file))
        resolved.append(arg)
    workdir.mkdir(parents=True, exist_ok=True)
    # Copy the schema input into the per-impl workdir for commands using it.
    source_schema = ROOT / ".cache" / "blood-differential" / "schema-input.json"
    if "{SCHEMA}" in " ".join(argv) and source_schema.exists():
        shutil.copyfile(source_schema, schema_file)
    try:
        proc = subprocess.run(base_cmd + resolved, cwd=ROOT, env=env,
                              capture_output=True, timeout=120)
        rc, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        rc, out, err = 124, exc.stdout or b"", b"[timeout]"
    # Normalize per-implementation work paths so output text is comparable.
    wd = str(workdir).encode("utf-8")
    out = out.replace(wd, b"{WORK}")
    err = err.replace(wd, b"{WORK}")
    files: dict[str, str] = {}
    for p in watch:
        target = p
        text = str(p)
        text = text.replace("{OUT}", str(outdir))
        text = text.replace("{OUTFILE}", str(outfile))
        text = text.replace("{CFG}", str(cfg))
        target = Path(text)
        if target.exists():
            prefix = target.name if target.is_file() else (target.name + "/")
            for key, value in tree_digest(target).items():
                files[prefix + key] = value
    return Result(rc, out, err, files)


@dataclass
class Case:
    name: str
    argv: list[str]
    python: bool = True
    watch: list[str] = field(default_factory=list)


def digest_result(result: Result) -> tuple[int, str, str, tuple[tuple[str, str], ...]]:
    return result.returncode, hashlib.sha256(result.stdout).hexdigest(), \
        hashlib.sha256(result.stderr).hexdigest(), tuple(sorted(result.files.items()))


def shorten(data: bytes, limit: int = 160) -> str:
    text = data.decode("utf-8", errors="replace").replace("\n", "\\n")
    return text if len(text) <= limit else text[:limit] + "…"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", metavar="PATH")
    parser.add_argument("--blood", default=str(BLOOD))
    parser.add_argument("--goose", default=str(GOOSE))
    parser.add_argument("--python", default=str(PYTHON))
    args = parser.parse_args()

    blood = Path(args.blood)
    goose = Path(args.goose)
    python = Path(args.python)
    if not blood.exists():
        print(f"missing Blood binary: {blood}", file=sys.stderr)
        return 2
    if not goose.exists():
        print(f"missing Goose binary: {goose}", file=sys.stderr)
        return 2

    schema = Schema()
    if FIXTURE_ROOT.exists():
        shutil.rmtree(FIXTURE_ROOT)
    FIXTURE_ROOT.mkdir(parents=True)
    d1 = FIXTURE_ROOT / "route_g1"
    d2 = FIXTURE_ROOT / "route_g2"
    dg = FIXTURE_ROOT / "gem_g2"
    dc = FIXTURE_ROOT / "catalog_g2"
    build_fixture(schema, d1, 1, G1_PATCH, ROUTE_G1_ROWS)
    route_csd = 'description\n1 fire_damage\n1\n# "Deals {0} Fire Damage"\n'
    build_fixture(schema, d2, 2, G2_PATCH, ROUTE_G2_ROWS,
                  {name: route_csd for name in (
                      "stat_descriptions.csd",
                      "passive_skill_stat_descriptions.csd",
                      "atlas_stat_descriptions.csd",
                      "passive_skill_variant_stat_descriptions.csd",
                      "atlas_variant_stat_descriptions.csd",
                      "passive_skill_aura_stat_descriptions.csd",
                      "gem_stat_descriptions.csd",
                      "map_stat_descriptions.csd",
                  )},
                  files={
                      "Metadata/Characters/Character.ot": "Stats\n{\n}\n",
                      "Metadata/Monsters/Monster.ot": "Stats\n{\n}\n",
                      "Data/Characters/Character.ot": "Stats\n{\n}\n",
                      "Data/Characters/Monster.ot": "Stats\n{\n}\n",
                  })
    build_fixture(schema, dg, 2, G2_PATCH, GEM_ROWS,
                  {"gem_stat_descriptions.csd":
                   'description\n1 base_fire_damage\n1\n# "Deals {0} Fire Damage"\n'}, bundle=True)
    build_fixture(schema, dc, 2, G2_CATALOG_PATCH, CATALOG_ROWS, bundle=True)
    schema_input = FIXTURE_ROOT / "schema-input.json"
    schema_input.write_text(json.dumps({
        "tables": [{
            "name": "Foo", "validFor": 2, "columns": [{
                "name": "Id", "type": "string", "array": False,
                "interval": False, "unique": True,
            }],
        }],
    }, separators=(",", ":")))

    data1, data2, datag, datac = str(d1), str(d2), str(dg), str(dc)
    datam = str(MINIMAL)

    cases: list[Case] = [
        Case("help", ["--help"]),
        Case("version", ["--version"]),
        Case("completion bash", ["--completion", "bash"]),
        Case("config show", ["config", "show", "--config", "{CFG}"]),
        Case("config set", ["config", "set", "language", "French", "--config", "{CFG}"],
             watch=["{CFG}"]),
        Case("unique find", ["unique", "find", "hail"]),
        Case("unique export", ["unique", "export", "Widowhail", "--format", "lua",
                               "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("table find", ["table", "find", "ItemClasses", "--game", "1"]),
        Case("table find missing", ["table", "find", "IndexableMonsterMods",
                                    "--patch", "0.5.5.10"]),
        Case("table export minimal default",
             ["table", "export", "--offline", "--quiet", "--game", "1",
              "--data-dir", datam, "ItemClasses"]),
        Case("table export minimal compact",
             ["table", "export", "--offline", "--quiet", "--game", "1",
              "--data-dir", datam, "ItemClasses", "--compact"]),
        Case("table export g2",
             ["table", "export", "--offline", "--quiet", "--game", "2",
              "--patch", G2_PATCH, "--data-dir", data2, "ItemClasses",
              "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("table export g1",
             ["table", "export", "--offline", "--quiet", "--game", "1",
              "--patch", G1_PATCH, "--data-dir", data1, "ItemClasses",
              "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("table catalog",
             ["table", "catalog", "--data-dir", datac, "--patch", G2_CATALOG_PATCH,
              "--output-dir", "{OUT}"], watch=["{OUT}"]),
        Case("wiki compare native error", ["wiki", "compare", "--live"]),
        Case("wiki audit native error", ["wiki", "audit", "--live"]),
        Case("build verify", ["build", "verify", "--offline", "--patch", "1.2.0",
                              "--cache-dir", "{TMPCACHE}"]),
        Case("schema generate", ["schema", "generate", "{SCHEMA}",
                                 "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("start", ["start"]),
        Case("item find",
             ["item", "find", "--data-dir", data2, "--patch", G2_PATCH, "Test"]),
        Case("item export",
             ["item", "export", "--data-dir", data2, "--patch", G2_PATCH,
              "--all", "--format", "wikitext", "--output-dir", "{OUT}"],
             watch=["{OUT}"]),
        Case("ascendancy export",
             ["ascendancy", "export", "--data-dir", data2, "--patch", G2_PATCH,
              "--all", "--output-dir", "{OUT}"], watch=["{OUT}"]),
        Case("gem find",
             ["gem", "find", "--data-dir", datag, "--patch", G2_PATCH, "Fire"]),
        Case("gem check",
             ["gem", "check", "--data-dir", datag, "--patch", G2_PATCH,
              "--format", "json", "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("gem export",
             ["gem", "export", "--data-dir", datag, "--patch", G2_PATCH,
              "Fireball", "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("gem inspect",
             ["gem", "inspect", "--data-dir", datag, "--patch", G2_PATCH,
              "Fireball", "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("gem package",
             ["gem", "package", "--data-dir", datag, "--patch", G2_PATCH,
              "Fireball", "--output-dir", "{OUT}"], watch=["{OUT}"]),
        Case("mod export",
             ["mod", "export", "--data-dir", data2, "--patch", G2_PATCH,
              "--id", "ModFire", "--output-dir", "{OUT}"], watch=["{OUT}"]),
        Case("passive export",
             ["passive", "export", "--data-dir", data2, "--patch", G2_PATCH,
              "--id", "passive_fire", "--output-dir", "{OUT}"], watch=["{OUT}"]),
        Case("mastery export",
             ["mastery", "export", "--data-dir", data1, "--patch", G1_PATCH,
              "--id", "fire_mastery", "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("area export",
             ["area", "export", "--data-dir", data2, "--patch", G2_PATCH,
              "--id", "G1_1", "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("monster export",
             ["monster", "export", "--data-dir", data2, "--patch", G2_PATCH,
              "--id", "Metadata/Monsters/Goblin", "--output-dir", "{OUT}"],
             watch=["{OUT}"]),
        Case("skill export",
             ["skill", "export", "--data-dir", data1, "--patch", G1_PATCH,
              "--id", "FireballPlayer", "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("incursion export",
             ["incursion", "export", "--data-dir", data1,
              "--id", "QueensChambersI", "--output-dir", "{OUT}"],
             watch=["{OUT}"]),
        Case("map export",
             ["map", "export", "--kind", "series", "--data-dir", data1,
              "--patch", G1_PATCH, "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("module export",
             ["module", "export", "tags", "--data-dir", data2, "--patch", G2_PATCH,
              "-o", "{OUTFILE}"], watch=["{OUTFILE}"]),
        Case("batch export",
             ["batch", "export", "--data-dir", data2, "--patch", G2_PATCH,
              "--output-dir", "{OUT}"], watch=["{OUT}"]),
        Case("reject repeated option",
             ["gem", "export", "--id", "bad", "--id", "worse"]),
        Case("wiki publish help", ["wiki", "publish", "--help"]),
        Case("gem check no data", ["gem", "check"]),
        Case("item export no data", ["item", "export", "--all"]),
    ]

    goose_cmd = [str(goose)]
    goose_environment = goose_env()
    blood_cmd = [str(blood)]
    python_cmd = [str(python), "-m", "pypoe"]

    results: list[tuple[Case, dict[str, Result]]] = []
    matches = 0
    for index, case in enumerate(cases):
        work = FIXTURE_ROOT / "work" / f"{index:02d}-{case.name.replace(' ', '_')}"
        if work.exists():
            shutil.rmtree(work)
        impls: dict[str, Result] = {}
        impls["blood"] = run_impl("blood", blood_cmd, case.argv, os.environ, work / "blood",
                                  [Path(p) for p in case.watch])
        impls["goose"] = run_impl("goose", goose_cmd, case.argv, goose_environment,
                                  work / "goose", [Path(p) for p in case.watch])
        if case.python and python.exists():
            impls["python"] = run_impl("python", python_cmd, case.argv, os.environ,
                                       work / "python", [Path(p) for p in case.watch])
        results.append((case, impls))
        if digest_result(impls["blood"]) == digest_result(impls["goose"]):
            matches += 1

    total = len(results)
    differences = total - matches
    exact_all = sum(
        1 for _, impls in results
        if "python" in impls
        and len({digest_result(r) for r in impls.values()}) == 1
    )
    bg_match_py_diff = sum(
        1 for _, impls in results
        if "python" in impls and digest_result(impls["blood"]) == digest_result(impls["goose"])
        and digest_result(impls["blood"]) != digest_result(impls["python"])
    )

    lines = [
        "# Blood vs Goose vs Python differential evidence",
        "",
        "Generated by `python3 tools/blood/differential.py --write docs/blood-differential.md`.",
        "Synthetic DAT fixtures are generated from `blood/data/schema.tsv` under",
        "`.cache/blood-differential/`; each implementation runs the same argv from",
        "the repository root and output files are compared by relative path, size",
        "and SHA-256.",
        "",
        f"- Cases: **{total}**",
        f"- Blood = Goose: **{matches}**",
        f"- Blood != Goose: **{differences}**",
        f"- Blood = Goose = Python: **{exact_all}** (where Python was run)",
        f"- Blood = Goose, Python differs: **{bg_match_py_diff}**",
        "",
        "| Case | Blood = Goose | Blood rc | Goose rc | Python rc | Blood=Goose=Python |",
        "|---|---|---|---:|---:|---|",
    ]

    def row_summary(case: Case, impls: dict[str, Result]) -> tuple[str, str, str, str, str]:
        b = impls["blood"]
        g = impls["goose"]
        same_bg = "yes" if digest_result(b) == digest_result(g) else "NO"
        p = impls.get("python")
        py_rc = str(p.returncode) if p else "n/a"
        same_all = "n/a"
        if p is not None:
            same_all = "yes" if len({digest_result(b), digest_result(g), digest_result(p)}) == 1 else "no"
        return same_bg, str(b.returncode), str(g.returncode), py_rc, same_all

    for case, impls in results:
        same_bg, brc, grc, pyrc, same_all = row_summary(case, impls)
        lines.append(f"| {case.name} | {same_bg} | {brc} | {grc} | {pyrc} | {same_all} |")

    lines += ["", "## Differences", ""]
    if differences == 0 and bg_match_py_diff == 0:
        lines.append("No differences found.")
    else:
        for case, impls in results:
            b = impls["blood"]
            g = impls["goose"]
            p = impls.get("python")
            same_bg = digest_result(b) == digest_result(g)
            py_same = p is not None and digest_result(b) == digest_result(p)
            if same_bg and (p is None or py_same):
                continue
            lines.append(f"### {case.name}")
            lines.append("")
            lines.append(f"Argv: `pypoe {' '.join(case.argv)}`")
            lines.append("")
            for label, r in [("Blood", b), ("Goose", g)] + ([("Python", p)] if p else []):
                lines.append(
                    f"- **{label}**: rc={r.returncode}, stdout={len(r.stdout)} bytes "
                    f"`{shorten(r.stdout)}`, stderr={len(r.stderr)} bytes `{shorten(r.stderr)}`, "
                    f"files={len(r.files)}"
                )
            if b.files != g.files:
                only_b = sorted(set(b.files) - set(g.files))
                only_g = sorted(set(g.files) - set(b.files))
                changed = sorted(k for k in set(b.files) & set(g.files) if b.files[k] != g.files[k])
                if only_b:
                    lines.append(f"  - files only in Blood: {', '.join(only_b[:12])}")
                if only_g:
                    lines.append(f"  - files only in Goose: {', '.join(only_g[:12])}")
                if changed:
                    lines.append(f"  - files with different bytes: {', '.join(changed[:12])}")
            if p is not None and not same_bg and digest_result(b) == digest_result(p):
                lines.append("  - Python matches Blood on this case.")
            if same_bg and p is not None and not py_same:
                lines.append("  - Blood matches Goose; Python differs on this case.")
            lines.append("")

    lines += [
        "## Notes",
        "",
        "- `wiki *`, online `build download`, and live network writes are expected to",
        "  match Goose's native-build unavailability only where the Go binaries share",
        "  the same error wording; any difference is listed above.",
        "- Synthetic fixtures cover a minimal schema-driven subset.  Missing output",
        "  parity here is not proof of full Goose behavior parity; it records exact",
        "  divergences for the generated fixture slice.",
        "- Python is the original oracle; where Python differs from Blood/Goose only in",
        "  wording or CLI surface, that is shown in the difference list rather than",
        "  hidden.",
        "- Goose CLI parser bug (documented reason where Goose disagrees with Python):",
        "  `skill export` and `incursion export` document `--data-dir` and `--patch` in",
        "  `goose/tests/fixtures/route-cases.tsv` lines 13 and 20 (and in their help",
        "  output), and Python and Blood both accept those local options. Goose does",
        "  not. In `goose/main.goose`, the option allowlist at lines 301-303 sets",
        "  `local` only when `route` is one of a fixed list or `wiki.len > 0`; line 200",
        "  sets `wiki` only for map, area, monster, mastery, passive, mod, ascendancy,",
        "  module, item and gem, so `skill export` and `incursion export` have empty",
        "  `wiki` (and neither route is in the fixed list). Lines 305-311 set `extra`",
        "  for only `--gem` on `skill export` and add no local options for either",
        "  route. Lines 313-314 therefore call `unknown_option`, which prints",
        "  `unrecognized arguments: --data-dir` via `goose/commands.goose` lines 68-71",
        "  and 94-99 and exits 2.",
        "  Expected parse: rc 0 for `incursion export` (Python and Blood both write the",
        "  room file) and rc 1 for `skill export` on the synthetic fixture (Python and",
        "  Blood pass the parser and fail later on missing/invalid `GrantedEffects`:",
        "  Blood `Error: Cannot decode Data/GrantedEffects.datc64: unexpected DAT",
        "  layout.`, Python `RUNTIME_ROWSIZE_MISMATCH`). Observed Goose instead gives",
        "  rc 2 with stderr `pypoe skill export: unrecognized arguments: --data-dir`",
        "  and `pypoe incursion export: unrecognized arguments: --data-dir` (exact",
        "  bytes in the difference entries above). This is a Goose parser bug: it",
        "  rejects the documented `--data-dir`/`--patch` options that the Python",
        "  oracle and Blood both accept, so it is not a Blood/Python behavior mismatch.",
        "",
        f"Result: **{'PASS' if differences == 0 else f'DIFFERENCES ({differences})'}**.",
        "",
    ]
    text = "\n".join(lines)
    if args.write:
        target = ROOT / args.write
        target.write_text(text)
        print(f"wrote {target}")
    else:
        print(text)
    print(f"cases={total} blood==goose={matches} differences={differences} "
          f"blood==goose==python={exact_all} blood==goose_python_diff={bg_match_py_diff}")
    return 0 if differences == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
