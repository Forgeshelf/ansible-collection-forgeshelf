"""Objects a grant or a rule covers: the instance, a shelf or a source."""

from __future__ import annotations

from typing import Any

from .client import ForgeshelfClient
from .shelf import find_shelf, list_shelves
from .source import find_forge, find_source, list_forges, list_sources

OBJECTS = ["instance", "shelf", "source"]
LEVELS = ["read", "maintain", "admin"]
SHELF_FIELDS = ("format", "slug")
SOURCE_FIELDS = ("forge", "owner", "repo")


def misplaced_fields(item: dict[str, Any]) -> str | None:
    """Why the shelf or source fields of an item do not fit its object, if they do not."""
    given = {f for f in SHELF_FIELDS + SOURCE_FIELDS if item.get(f) is not None}
    allowed = {"instance": set(), "shelf": set(SHELF_FIELDS), "source": set(SOURCE_FIELDS)}[item["object"]]
    if given - allowed:
        return f"{', '.join(sorted(given - allowed))} do not apply to {item['object']}"
    if item["object"] == "shelf" and not (item.get("format") and item.get("slug")):
        return "a shelf needs its format and slug"
    if item["object"] == "source" and not (item.get("owner") and item.get("repo")):
        return "a source needs its owner and repo"
    return None


class Targets:
    """Looks up shelves and sources by name, listing each kind once."""

    def __init__(self, client: ForgeshelfClient):
        self.client = client
        self._shelves = None
        self._forges = None
        self._sources = None

    def resolve(self, item: dict[str, Any]) -> tuple[str | None, str]:
        """The id of the shelf or source an item names (None for the instance or when
        unknown), and a readable name for messages."""
        if item["object"] == "instance":
            return None, "instance"
        if item["object"] == "shelf":
            if self._shelves is None:
                self._shelves = list_shelves(self.client)
            shelf = find_shelf(self._shelves, item["format"], item["slug"].strip())
            return (shelf["id"] if shelf else None), f"shelf {item['format']}/{item['slug'].strip()}"
        if self._forges is None:
            self._forges = list_forges(self.client)
            self._sources = list_sources(self.client)
        forge = find_forge(self._forges, item.get("forge"))
        source = find_source(self._sources, forge["id"], item["owner"], item["repo"]) if forge else None
        return (source["id"] if source else None), f"source {item.get('forge') or 'default forge'}:{item['owner']}/{item['repo']}"
