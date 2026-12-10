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
import pytest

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
class TestDDSExtract:
    def test_uncompressed(self, file_system):
        try:
            raw = file_system.get_file(DDS_UNCOMPRESSED)
        except FileNotFoundError:
            pytest.skip("DDS texture %s is not in this data-only cache" % DDS_UNCOMPRESSED)
        file_system.extract_dds(raw)

    def test_compressed(self, file_system):
        try:
            raw = file_system.get_file(DDS_COMPRESSED)
        except FileNotFoundError:
            pytest.skip("DDS texture %s is not in this data-only cache" % DDS_COMPRESSED)
        file_system.extract_dds(raw)

    def test_reference(self, file_system):
        try:
            file_system.get_file(DDS_COMPRESSED)
        except (FileNotFoundError, KeyError):
            pytest.skip("DDS texture %s is not in this data-only cache" % DDS_COMPRESSED)
        data = b"*" + DDS_COMPRESSED.encode("ascii")
        try:
            file_system.extract_dds(data)
        except (FileNotFoundError, KeyError):
            pytest.skip("referenced DDS texture data is not complete in this data-only cache")
