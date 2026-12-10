"""
Tests for PyPoE.poe.file.ggpk

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | tests/PyPoE/poe/file/test_ggpk.py                                |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Tests for ggpk.py

Agreement
===============================================================================

See PyPoE/LICENSE

.. todo::

    * The entire test I suppose
"""

# =============================================================================
# Imports
# =============================================================================

# Python

# 3rd Party
import brotli

from PyPoE.poe.file.file_system import FileSystem

# self

# =============================================================================
# Setup
# =============================================================================

DDS_UNCOMPRESSED = "Art/Textures/Characters/Adventurer/adventurerPalid_colour.dds"
DDS_COMPRESSED = "Art/2DArt/BuffIcons/AssassinsMark.dds"

# =============================================================================
# Tests
# =============================================================================


# These tests will raise errors if something is wrong, like decompression
# errors
DDS_STUB = b"DDS " + (b"\0" * 124)


class TestDDSExtract:
    def test_uncompressed(self, tmp_path):
        file_system = FileSystem(str(tmp_path))
        assert file_system.extract_dds(DDS_STUB).startswith(b"DDS ")

    def test_compressed(self, tmp_path):
        file_system = FileSystem(str(tmp_path))
        compressed = brotli.compress(DDS_STUB)
        raw = len(DDS_STUB).to_bytes(4, "little") + compressed
        assert file_system.extract_dds(raw).startswith(b"DDS ")

    def test_reference(self, tmp_path):
        target = tmp_path / "reference.dds"
        target.write_bytes(DDS_STUB)
        file_system = FileSystem(str(tmp_path))
        assert file_system.extract_dds(b"*reference.dds") == DDS_STUB
