"""Run one poe2wiki builder offline and print one PAGE line per result.

This is an audit helper for complete-data dry runs. It replaces the WikiHandler
with a local collector, so no wiki connection is opened and no page text is
printed. Pass the normal exporter arguments after the script name.
"""

import sys

from PyPoE.cli.exporter import core
from PyPoE.cli.exporter.poe2wiki.handler import WikiHandler


def audit_handle(self, *args, result, cmdargs, **kwargs):
    for row in result:
        pages = row["wiki_page"]
        if isinstance(pages, str):
            pages = [{"page": pages}]
        for page in pages:
            print("PAGE\t%s" % page["page"], flush=True)
    return None


WikiHandler.handle = audit_handle

if __name__ == "__main__":
    core.main()
