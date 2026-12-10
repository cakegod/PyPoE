"""Lazy aliases for dotted imports removed by the source layout migration.

Only legacy entry packages activate the finder. Aliases reuse the canonical
module object so class identity, global config, and caches remain shared.
"""

import sys
from importlib import import_module
from importlib.abc import Loader, MetaPathFinder
from importlib.machinery import ModuleSpec

_PREFIX = "PyPoE."
_ALIASES = {
    "cli.config": "cli.configuration",
    "cli.core": "cli.console",
    "cli.exporter._command_args": "wiki.arguments",
    "cli.exporter._icon_math": "wiki.images",
    "cli.exporter._lua_tokens": "wiki.lua_tokens",
    "cli.exporter._parser_common": "wiki.parser_base",
    "cli.exporter._selectors": "wiki.selection",
    "cli.exporter._unique_copy": "wiki.unique_copy",
    "cli.exporter._wikitext": "wiki.wikitext",
    "cli.exporter.core": "cli.export",
    "cli.exporter.dat": "table_export",
    "cli.exporter.dat.handler": "table_export.command",
    "cli.exporter.dat.parsers": None,
    "cli.exporter.dat.parsers.json": "table_export.json",
    "cli.exporter.poe2wiki": "wiki.poe2",
    "cli.exporter.poe2wiki.admin": "wiki.poe2.admin",
    "cli.exporter.poe2wiki.admin.unique": "wiki.poe2.admin.unique",
    "cli.exporter.poe2wiki.all": "wiki.poe2.batch",
    "cli.exporter.poe2wiki.core": "wiki.poe2.command",
    "cli.exporter.poe2wiki.handler": "wiki.poe2.publisher",
    "cli.exporter.poe2wiki.page": "wiki.poe2.page",
    "cli.exporter.poe2wiki.parser": "wiki.poe2.parser",
    "cli.exporter.poe2wiki.parsers": None,
    "cli.exporter.poe2wiki.parsers.area": "wiki.poe2.areas",
    "cli.exporter.poe2wiki.parsers.ascendancy": "wiki.poe2.ascendancies",
    "cli.exporter.poe2wiki.parsers.incursion": "wiki.poe2.incursion",
    "cli.exporter.poe2wiki.parsers.item": "wiki.poe2.items",
    "cli.exporter.poe2wiki.parsers.itemconstants": "wiki.poe2.item_constants",
    "cli.exporter.poe2wiki.parsers.lua": "wiki.poe2.lua",
    "cli.exporter.poe2wiki.parsers.mods": "wiki.poe2.mods",
    "cli.exporter.poe2wiki.parsers.monster": "wiki.poe2.monsters",
    "cli.exporter.poe2wiki.parsers.passives": "wiki.poe2.passives",
    "cli.exporter.poe2wiki.parsers.skill": "wiki.poe2.skills",
    "cli.exporter.poe2wiki.parsers.unique": "wiki.poe2.uniques",
    "cli.exporter.poe2wiki.runner": "wiki.poe2.runner",
    "cli.exporter.util": "cli.export_paths",
    "cli.exporter.wiki": "wiki.poe1",
    "cli.exporter.wiki.admin": "wiki.poe1.admin",
    "cli.exporter.wiki.admin.unique": "wiki.poe1.admin.unique",
    "cli.exporter.wiki.core": "wiki.poe1.command",
    "cli.exporter.wiki.handler": "wiki.poe1.publisher",
    "cli.exporter.wiki.parser": "wiki.poe1.parser",
    "cli.exporter.wiki.parsers": None,
    "cli.exporter.wiki.parsers.area": "wiki.poe1.areas",
    "cli.exporter.wiki.parsers.incursion": "wiki.poe1.incursion",
    "cli.exporter.wiki.parsers.item": "wiki.poe1.items",
    "cli.exporter.wiki.parsers.itemconstants": "wiki.poe1.item_constants",
    "cli.exporter.wiki.parsers.lua": "wiki.poe1.lua",
    "cli.exporter.wiki.parsers.maps": "wiki.poe1.maps",
    "cli.exporter.wiki.parsers.masteries": "wiki.poe1.masteries",
    "cli.exporter.wiki.parsers.mods": "wiki.poe1.mods",
    "cli.exporter.wiki.parsers.monster": "wiki.poe1.monsters",
    "cli.exporter.wiki.parsers.passives": "wiki.poe1.passives",
    "cli.exporter.wiki.parsers.skill": "wiki.poe1.skills",
    "cli.handler": "cli.commands",
    "poe": "game",
    "poe._enum": "game.constants._enum",
    "poe.constants": "game.constants",
    "poe.file": "game.formats",
    "poe.file._psg": "game.formats._passive_graph",
    "poe.file.bundle": "game.storage.bundle",
    "poe.file.dat": "game.formats.dat",
    "poe.file.dgr": "game.formats.dgr",
    "poe.file.file_set": "game.formats.file_set",
    "poe.file.file_system": "game.storage.filesystem",
    "poe.file.ggpk": "game.storage.ggpk",
    "poe.file.idl": "game.formats.idl",
    "poe.file.idt": "game.formats.idt",
    "poe.file.it": "game.formats.it",
    "poe.file.ot": "game.formats.ot",
    "poe.file.psg": "game.formats.passive_graph",
    "poe.file.psg2": "game.formats.passive_graph_poe2",
    "poe.file.shared": "game.formats.common",
    "poe.file.shared.cache": "game.formats.common.cache",
    "poe.file.shared.keyvalues": "game.formats.common.keyvalues",
    "poe.file.specification": "game.schemas",
    "poe.file.specification.data": None,
    "poe.file.specification.data.alpha": "game.schemas.poe1.alpha",
    "poe.file.specification.data.beta": "game.schemas.poe1.beta",
    "poe.file.specification.data.generated": "game.schemas.poe1.generated",
    "poe.file.specification.data.poe2": "game.schemas.poe2",
    "poe.file.specification.data.stable": "game.schemas.poe1.stable",
    "poe.file.specification.errors": "game.schemas.errors",
    "poe.file.specification.fields": "game.schemas.fields",
    "poe.file.specification.generation": "game.schemas.generator",
    "poe.file.specification.generation.column_naming": "game.schemas.generator.column_names",
    "poe.file.specification.generation.custom_attributes": "game.schemas.generator.custom_attributes",
    "poe.file.specification.generation.import_dat_schema": "game.schemas.generator.import_schema",
    "poe.file.specification.generation.template": "game.schemas.generator.template",
    "poe.file.specification.generation.virtual_fields": "game.schemas.generator.virtual_fields",
    "poe.file.stat_filters": "game.formats.stat_filters",
    "poe.file.table_paths": "game.formats.table_paths",
    "poe.file.translations": "game.formats.translations",
    "poe.file.tsi": "game.formats.tsi",
    "poe.patchserver": "game.storage.patch_server",
    "poe.path": "game.installation",
    "poe.poe1constants": "game.constants.poe1",
    "poe.poe2constants": "game.constants.poe2",
    "poe.sim": "game.simulation",
    "poe.sim.item": "game.simulation.item",
    "poe.sim.mods": "game.simulation.mods",
    "poe.sim.monster": "game.simulation.monster",
    "poe.sim.poe1formula": "game.simulation.poe1_formulas",
    "poe.sim.poe2formula": "game.simulation.poe2_formulas",
    "poe.text": "game.text",
    "shared": "support",
    "shared.config": "support.config",
    "shared.config.validator": "support.config.validator",
    "shared.containers": "support.containers",
    "shared.decorators": "support.decorators",
    "shared.mixins": "support.mixins",
    "shared.murmur2": "support.murmur2",
    "ui": "legacy_ui",
    "ui.ggpk_viewer": "legacy_ui.ggpk_viewer",
    "ui.ggpk_viewer.core": "legacy_ui.ggpk_viewer.core",
    "ui.ggpk_viewer.menu": "legacy_ui.ggpk_viewer.menu",
    "ui.ggpk_viewer.toolbar": "legacy_ui.ggpk_viewer.toolbar",
    "ui.launchpad": "legacy_ui.launchpad",
    "ui.shared": "legacy_ui.shared",
    "ui.shared.dialog": "legacy_ui.shared.dialog",
    "ui.shared.file": "legacy_ui.shared.file",
    "ui.shared.file.ggpk": "legacy_ui.shared.file.ggpk",
    "ui.shared.file.handler": "legacy_ui.shared.file.handler",
    "ui.shared.file.manager": "legacy_ui.shared.file.manager",
    "ui.shared.file.model": "legacy_ui.shared.file.model",
    "ui.shared.proxy_filter_model": "legacy_ui.shared.proxy_filter_model",
    "ui.shared.regex_widgets": "legacy_ui.shared.regex_widgets",
    "ui.shared.settings": "legacy_ui.shared.settings",
    "ui.shared.table_context_menus": "legacy_ui.shared.table_context_menus",
}

_RUNNABLE = {
    "cli.exporter.core",
    "poe.file.specification.generation.import_dat_schema",
}


# Python's from-list handling uses the canonical module name after an alias
# resolves. Keep from-imports of renamed children available on legacy packages.
_CHILDREN = {}
for _path in _ALIASES:
    _parent, _, _child = _path.rpartition(".")
    _CHILDREN.setdefault(_parent, set()).add(_child)


def _forward(fullname, target):
    module = import_module(_PREFIX + target)
    children = _CHILDREN.get(fullname.removeprefix(_PREFIX))
    if children:
        fallback = getattr(module, "__getattr__", None)

        def __getattr__(name):
            if name in children:
                return import_module(f"{fullname}.{name}")
            if fallback is not None:
                return fallback(name)
            raise AttributeError(f"module {module.__name__!r} has no attribute {name!r}")

        module.__getattr__ = __getattr__
    sys.modules[fullname] = module


class _AliasLoader(Loader):
    def __init__(self, fullname, target):
        self.fullname = fullname
        self.target = target

    def create_module(self, spec):
        # Do not let importlib overwrite metadata on the canonical module.
        return None

    def exec_module(self, module):
        if self.target is not None:
            _forward(self.fullname, self.target)
        else:
            module.__all__ = []
            registries = {
                "cli.exporter.wiki.parsers": ("wiki.poe1.builders", "WIKI_HANDLERS"),
                "cli.exporter.poe2wiki.parsers": ("wiki.poe2.builders", "WIKI_BUILDERS"),
            }
            registry = registries.get(self.fullname.removeprefix(_PREFIX))
            if registry is not None:
                path, name = registry
                setattr(module, name, getattr(import_module(_PREFIX + path), name))
                module.__all__ = [name]

    def get_code(self, fullname):
        if fullname.removeprefix(_PREFIX) not in _RUNNABLE:
            return None
        return compile(
            f"from {_PREFIX}{self.target} import main\nraise SystemExit(main())",
            f"<{fullname}>",
            "exec",
        )


class _AliasFinder(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith(_PREFIX):
            return None
        key = fullname.removeprefix(_PREFIX)
        if key not in _ALIASES:
            return None
        canonical = _ALIASES[key]
        # A retired empty package is still a valid parent for its aliases.
        return ModuleSpec(fullname, _AliasLoader(fullname, canonical), is_package=canonical is None)


_FINDER = _AliasFinder()


def install():
    if _FINDER not in sys.meta_path:
        sys.meta_path.insert(0, _FINDER)


def alias(fullname):
    """Activate the bridge and forward a physical legacy namespace."""
    install()
    _forward(fullname, _ALIASES[fullname.removeprefix(_PREFIX)])
