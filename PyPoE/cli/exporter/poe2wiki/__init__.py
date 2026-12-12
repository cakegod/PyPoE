"""Path of Exile 2 wiki exporter."""

from PyPoE.cli.exporter.wiki_common import WikiTarget

TARGET = WikiTarget(
    command="poe2wiki",
    description="PoE2 Wiki Exporter",
    sequel=2,
    sites={"English": "www.poe2wiki.net/w"},
)
