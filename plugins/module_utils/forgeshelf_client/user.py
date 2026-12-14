"""User accounts and their grants (/api/v1/users)."""

from __future__ import annotations

import re
from typing import Any

from .client import ForgeshelfClient, path_segment
from .common import snake_case

ROLES = ["admin", "user"]
OBJECTS = ["instance", "shelf", "source"]
LEVELS = ["read", "maintain", "admin"]
MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 1024
_USERNAME = re.compile(r"[A-Za-z0-9._-]{1,64}")


def valid_username(username: str) -> bool:
    return bool(_USERNAME.fullmatch(username))


def valid_display_name(name: str) -> bool:
    return 1 <= len(name.strip()) <= 100


def valid_password(password: str) -> bool:
    return MIN_PASSWORD_LEN <= len(password) <= MAX_PASSWORD_LEN


def find_user(users: list[dict[str, Any]], username: str) -> dict[str, Any] | None:
    return next((u for u in users if u.get("username") == username), None)


def local_grants(user: dict[str, Any]) -> list[dict[str, Any]]:
    """The grants given by hand, as the grants request takes them."""
    return normalize_grants(
        [g for g in user.get("grants") or [] if g.get("origin") in (None, "local")]
    )


def normalize_grants(grants: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One grant per object, the highest level, in a stable order, as the server keeps them."""
    best: dict[tuple[str, str | None], str] = {}
    for g in grants:
        key = (g["object"], g.get("id"))
        if key not in best or LEVELS.index(g["level"]) > LEVELS.index(best[key]):
            best[key] = g["level"]
    result = []
    for (obj, obj_id), level in sorted(best.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        grant = {"object": obj, "level": level}
        if obj_id is not None:
            grant["id"] = obj_id
        result.append(grant)
    return result


def to_result(user: dict[str, Any]) -> dict[str, Any]:
    result = snake_case({k: v for k, v in user.items() if k != "grants"})
    result["grants"] = [snake_case(g) for g in user.get("grants") or []]
    return result


def list_users(client: ForgeshelfClient) -> list[dict[str, Any]]:
    return client.request("GET", "/users") or []


def create_user(client: ForgeshelfClient, body: dict[str, Any]) -> dict[str, Any]:
    return client.request("POST", "/users", body)


def update_user(client: ForgeshelfClient, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    return client.request("PUT", f"/users/{path_segment(user_id)}", body)


def set_grants(client: ForgeshelfClient, user_id: str, grants: list[dict[str, Any]]) -> dict[str, Any]:
    return client.request("PUT", f"/users/{path_segment(user_id)}/grants", grants)
