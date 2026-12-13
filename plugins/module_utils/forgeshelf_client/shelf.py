"""Shelves (/api/v1/shelves): the repositories clients see."""

from __future__ import annotations

import re
from typing import Any

from .client import ForgeshelfClient, path_segment
from .common import snake_case

SHELF_FORMATS = ["alpine", "appimage", "apt", "arch", "fdroid", "rpm"]
VISIBILITIES = ["private", "public"]
PACKAGE_FORMATS = {
    "alpine": "alpine",
    "appimage": "appimage",
    "apt": "deb",
    "arch": "arch",
    "fdroid": "apk",
    "rpm": "rpm",
}
DEFAULT_SLUG = "default"
_SLUG = re.compile(r"[a-z][a-z0-9-]{0,31}")


def valid_slug(slug: str) -> bool:
    return bool(_SLUG.fullmatch(slug))


def valid_name(name: str) -> bool:
    return 1 <= len(name.strip()) <= 100


def find_shelf(shelves: list[dict[str, Any]], shelf_format: str, slug: str) -> dict[str, Any] | None:
    for shelf in shelves:
        if shelf.get("format") == shelf_format and shelf.get("slug") == slug:
            return shelf
    return None


def current_request(shelf: dict[str, Any]) -> dict[str, Any]:
    """The request body that would leave the shelf as it is."""
    auto = bool(shelf.get("autoInclude"))
    return {
        "name": str(shelf.get("name", "")).strip(),
        "visibility": shelf.get("visibility"),
        "autoInclude": auto,
        "sourceIds": [] if auto else sorted(s["id"] for s in shelf.get("sources") or []),
    }


def to_result(shelf: dict[str, Any], forges: list[dict[str, Any]]) -> dict[str, Any]:
    """A shelf as modules return it: snake_case keys, its sources with their forge name."""
    names = {f.get("id"): f.get("name") for f in forges}
    result = snake_case({k: v for k, v in shelf.items() if k not in ("sources", "ownKey", "channels")})
    result["sources"] = [
        dict(snake_case(s), forge=names.get(s.get("forgeId"))) for s in shelf.get("sources") or []
    ]
    result["own_key"] = snake_case(shelf["ownKey"]) if shelf.get("ownKey") else None
    channels = shelf.get("channels")
    if channels is not None:
        result["channels"] = {
            name: snake_case(dict(channel, published=snake_case(channel["published"]) if channel.get("published") else None))
            for name, channel in channels.items()
        }
    return result


def list_shelves(client: ForgeshelfClient) -> list[dict[str, Any]]:
    return client.request("GET", "/shelves") or []


def create_shelf(client: ForgeshelfClient, shelf_format: str, slug: str, body: dict[str, Any]) -> dict[str, Any]:
    return client.request("POST", "/shelves", dict(body, format=shelf_format, slug=slug))


def update_shelf(client: ForgeshelfClient, shelf_id: str, body: dict[str, Any]) -> dict[str, Any]:
    return client.request("PUT", f"/shelves/{path_segment(shelf_id)}", body)


def delete_shelf(client: ForgeshelfClient, shelf_id: str) -> None:
    client.request("DELETE", f"/shelves/{path_segment(shelf_id)}")


def create_signing_key(client: ForgeshelfClient, shelf_id: str) -> dict[str, Any]:
    return client.request("POST", f"/shelves/{path_segment(shelf_id)}/signing-key")


def delete_signing_key(client: ForgeshelfClient, shelf_id: str) -> dict[str, Any]:
    return client.request("DELETE", f"/shelves/{path_segment(shelf_id)}/signing-key")
