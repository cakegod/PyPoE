"""
Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/poe/file/psg.py                                            |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Support for .psg (Passive Skill Graph) file format.

Agreement
===============================================================================

See PyPoE/LICENSE

Documentation
===============================================================================

Public API
-------------------------------------------------------------------------------

API for common and every day use.

.. autoclass:: PSGFile
    :inherited-members:

Internal API
-------------------------------------------------------------------------------

API for internal use, but still may be useful to work with more directly.

.. autoclass:: GraphGroup

.. autoclass:: GraphGroupNode
"""

from collections import OrderedDict

from PyPoE.poe.file._psg import PSG_COL as PSG_COL
from PyPoE.poe.file._psg import GraphGroupBase, GraphGroupNodeBase, PSGFileBase

__all__ = ["PSGFile"]


class GraphGroup(GraphGroupBase):
    __doc__ = GraphGroupBase.__doc__
    __slots__ = ["x", "y", "id", "nodes", "flag"]
    _REPR_EXTRA_ATTRIBUTES = OrderedDict((("nodes", None),))


class GraphGroupNode(GraphGroupNodeBase):
    __doc__ = GraphGroupNodeBase.__doc__
    __slots__ = ["parent", "passive_skill", "radius", "position", "connections"]


class PSGFile(PSGFileBase):
    __doc__ = PSGFileBase.__doc__
    _group_type = GraphGroup
    _node_type = GraphGroupNode

    @staticmethod
    def _from_relational_reader(reader):
        return reader.get_file("Data/PassiveSkills.dat").reader


if __name__ == "__main__":
    psg = PSGFile()
    psg.read("C:/Temp/Metadata/PassiveSkillGraph.psg")
