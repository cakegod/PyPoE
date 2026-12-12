"""Shared mechanics for the two wiki exporters."""

from dataclasses import dataclass

from PyPoE.poe.constants import VERSION


@dataclass(frozen=True)
class WikiTarget:
    command: str
    description: str
    sequel: int
    sites: dict[str, str]

    def schema_version(self, configured: VERSION) -> VERSION:
        """Select the schema for this command without rewriting the user's profile."""
        if self.sequel == 2:
            return VERSION.POE2
        if configured in (VERSION.POE2, VERSION.POE2_STABLE):
            return VERSION.DEFAULT
        return configured
