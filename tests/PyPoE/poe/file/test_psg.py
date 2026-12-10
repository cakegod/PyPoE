"""
Tests for PyPoE.poe.file.psg

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | tests/PyPoE/poe/file/test_psg.py                                 |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================



Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import struct
from types import SimpleNamespace

import pytest

from PyPoE.poe.file import psg, psg2
from PyPoE.poe.file.dat import RelationalReader

# self

# =============================================================================
# Setup
# =============================================================================

# =============================================================================
# Fixtures
# =============================================================================

# =============================================================================
# Tests
# =============================================================================


def test_psg(file_system, rr):
    path = "Metadata/PassiveSkillGraph.psg"
    try:
        raw = file_system.get_file(path)
    except FileNotFoundError:
        pytest.skip(
            "%s is not in this data-only cache (data root: %s)" % (path, file_system.root_path)
        )
    f = psg.PSGFile(passive_skills_dat_file=rr)
    f.read(raw)


def passive_graph(root_curvature=0):
    header = bytes((7, 8, 2, 1, 6))
    roots = struct.pack("<III", 1, 12, root_curvature)
    group = struct.pack("<IffIIbI", 1, 2.5, -4.0, 1, 0, 0, 1)
    node = struct.pack("<IIIIIi", 12, 2, 3, 1, 34, -1)
    return header + roots + group + node


@pytest.mark.parametrize("module", [psg, psg2])
def test_psg_decodes_local_graph(module):
    graph = module.PSGFile()
    assert not graph.is_read
    graph.read(passive_graph())
    assert graph.is_read
    assert graph.unk == (7, 8)
    assert graph.skills_per_orbit == (1, 6)
    assert graph.root_passives == [12]
    (group,) = graph.groups
    assert type(group) is module.GraphGroup
    assert (group.id, group.point, group.flag) == (0, (2.5, -4.0), 1)
    (node,) = group.nodes
    assert type(node) is module.GraphGroupNode
    assert node.parent is group
    assert (node.passive_skill, node.radius, node.position) == (12, 2, 3)
    assert node.connections == [34] and node.splines == [-1]

    with pytest.raises(
        ValueError, match="Unknown extra value 1 set for root passive 12 at offset 9"
    ):
        graph.read(passive_graph(root_curvature=1))
    assert graph.root_passives == [12]  # Decoding retains its original partial-update order.


@pytest.mark.parametrize(
    "module, method, table",
    [
        (psg, "getitem", "PassiveSkills.dat"),
        (psg2, "get_file", "Data/PassiveSkills.dat"),
    ],
)
def test_psg_relational_reader_preserves_lookup_and_record_identity(module, method, table):
    calls = []
    root, connection = object(), object()
    reader = SimpleNamespace(
        index={"PassiveSkillGraphId": {12: root, 34: connection}},
        build_index=lambda column: calls.append(("index", column)),
    )

    class FixtureReader(RelationalReader):
        def __init__(self):
            pass

        def __getitem__(self, path):
            calls.append(("getitem", path))
            return reader

        def get_file(self, path):
            calls.append(("get_file", path))
            return SimpleNamespace(reader=reader)

    graph = module.PSGFile(FixtureReader())
    graph.read(passive_graph())
    assert calls == [(method, table), ("index", "PassiveSkillGraphId")]
    assert graph.passive_skills_dat_file is reader
    assert graph.root_passives[0] is root
    assert graph.groups[0].nodes[0].passive_skill is root
    assert graph.groups[0].nodes[0].connections[0] is connection
