"""Compatibility alias for the legacy ``PyPoE`` package name.

New code must import :mod:`pypoe`. This module keeps the old public import
path working for applications that have not moved to the lowercase name yet.
"""

from pypoe.compat import install_alias

if __name__ == "__main__":
    from pypoe.__main__ import main

    raise SystemExit(main())

install_alias(__name__)
