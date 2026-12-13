"""Notification channels (/api/v1/notifications): webhooks, ntfy topics, emails."""

from __future__ import annotations

import re
from typing import Any

from .client import ForgeshelfClient, path_segment
from .common import snake_case

KINDS = ["email", "ntfy", "webhook"]
SECRET_FIELDS = {"webhook": "secret", "ntfy": "token"}
MAX_RECIPIENTS = 20
_TOPIC = re.compile(r"[A-Za-z0-9_-]{1,64}")
_ADDRESS = re.compile(r"[^@\s]+@[^@\s]+")


def valid_name(name: str) -> bool:
    return 1 <= len(name.strip()) <= 100


def http_url(url: str) -> str | None:
    url = url.strip()
    if url.startswith(("https://", "http://")) and len(url) <= 2048:
        return url
    return None


def valid_topic(topic: str) -> bool:
    return bool(_TOPIC.fullmatch(topic.strip()))


def invalid_addresses(to: list[str]) -> list[str]:
    return [a for a in to if not _ADDRESS.fullmatch(a)]


def recipients(to: list[str]) -> list[str]:
    return [a.strip() for a in to if a.strip()]


def find_channels(channels: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    return [c for c in channels if str(c.get("name", "")).strip() == name.strip()]


def current_request(channel: dict[str, Any]) -> dict[str, Any]:
    """The request body that would leave the channel as it is, secrets kept."""
    view = channel.get("target") or {}
    kind = view.get("kind")
    if kind == "webhook":
        target = {"kind": kind, "url": view.get("url")}
    elif kind == "ntfy":
        target = {"kind": kind, "server": view.get("server"), "topic": view.get("topic")}
    else:
        target = {"kind": kind, "to": list(view.get("to") or [])}
    return {
        "name": str(channel.get("name", "")).strip(),
        "target": target,
        "enabled": bool(channel.get("enabled")),
        "includePrereleases": bool(channel.get("includePrereleases")),
        "sourceIds": sorted(channel.get("sourceIds") or []),
    }


def has_secret(channel: dict[str, Any]) -> bool:
    view = channel.get("target") or {}
    return bool(view.get("hasSecret") or view.get("hasToken"))


def to_result(channel: dict[str, Any]) -> dict[str, Any]:
    result = snake_case({k: v for k, v in channel.items() if k != "target"})
    result["target"] = snake_case(channel.get("target") or {})
    return result


def list_channels(client: ForgeshelfClient) -> dict[str, Any]:
    return client.request("GET", "/notifications") or {"emailConfigured": False, "channels": []}


def create_channel(client: ForgeshelfClient, body: dict[str, Any]) -> dict[str, Any]:
    return client.request("POST", "/notifications", body)


def update_channel(client: ForgeshelfClient, channel_id: str, body: dict[str, Any]) -> dict[str, Any]:
    return client.request("PUT", f"/notifications/{path_segment(channel_id)}", body)


def delete_channel(client: ForgeshelfClient, channel_id: str) -> None:
    client.request("DELETE", f"/notifications/{path_segment(channel_id)}")
