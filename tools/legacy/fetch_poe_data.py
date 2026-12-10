#!/usr/bin/env python3
"""Compatibility wrapper for the installed ``pypoe_fetch`` command."""

from PyPoE.cli.fetch import main

if __name__ == "__main__":
    raise SystemExit(main())
