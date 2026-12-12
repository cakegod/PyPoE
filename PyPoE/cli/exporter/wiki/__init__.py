"""Path of Exile 1 wiki exporter."""

from PyPoE.cli.exporter.wiki_common import WikiTarget

TARGET = WikiTarget(
    command="wiki",
    description="Wiki Exporter",
    sequel=1,
    sites={"English": "www.poewiki.net/w"},
)
