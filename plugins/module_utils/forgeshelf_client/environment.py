"""Environments of a shelf: a published state pinned under a name."""

from __future__ import annotations

import re
from typing import Any

from .client import ForgeshelfClient, path_segment
from .common import snake_case

CHANNELS = ["prerelease", "stable"]
RESERVED_NAMES = ["stable", "prerelease", "repo", "pool", "dists", "repodata", "icons"]
_NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")


def valid_name(name: str) -> bool:
    return bool(_NAME.fullmatch(name)) and name not in RESERVED_NAMES


def find_environment(environments: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((e for e in environments if e.get("name") == name), None)


def channel_published_at(environment: dict[str, Any], shelf: dict[str, Any]) -> str | None:
    published = ((shelf.get("channels") or {}).get(environment.get("channel")) or {}).get("published")
    return published.get("publishedAt") if published else None


def served_published_at(environment: dict[str, Any]) -> str | None:
    """When the snapshot the environment serves was published: a rollback
    serves the promotion it points to, when that one is among those listed."""
    versions = {v.get("id"): v for v in environment.get("versions") or []}
    version = (environment.get("versions") or [None])[0]
    for _step in range(len(versions)):
        if version is None or version.get("source") != "rollback":
            break
        version = versions.get(version.get("sourceId"))
    else:
        return None
    return version.get("snapshotPublishedAt") if version else None


def serves_latest(environment: dict[str, Any], shelf: dict[str, Any]) -> bool | None:
    """Whether the environment serves the snapshot its channel publishes now;
    None when the channel is not published yet."""
    published_at = channel_published_at(environment, shelf)
    if published_at is None:
        return None
    return served_published_at(environment) == published_at


def to_result(environment: dict[str, Any], shelf: dict[str, Any]) -> dict[str, Any]:
    result = snake_case({k: v for k, v in environment.items() if k != "versions"})
    result["versions"] = [snake_case(v) for v in environment.get("versions") or []]
    result["format"] = shelf.get("format")
    result["slug"] = shelf.get("slug")
    return result


def list_environments(client: ForgeshelfClient, shelf_id: str) -> list[dict[str, Any]]:
    return client.request("GET", f"/shelves/{path_segment(shelf_id)}/environments") or []


def create_environment(client: ForgeshelfClient, shelf_id: str, name: str, channel: str) -> dict[str, Any]:
    return client.request("POST", f"/shelves/{path_segment(shelf_id)}/environments", {"name": name, "channel": channel})


def promote_environment(client: ForgeshelfClient, environment_id: str) -> dict[str, Any]:
    return client.request("POST", f"/environments/{path_segment(environment_id)}/promote")


def delete_environment(client: ForgeshelfClient, environment_id: str) -> None:
    client.request("DELETE", f"/environments/{path_segment(environment_id)}")
