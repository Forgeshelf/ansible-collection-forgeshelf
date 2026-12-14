"""Rules from an identity provider's groups to a role or a grant (/api/v1/group-rules)."""

from __future__ import annotations

from typing import Any

from .client import ForgeshelfClient, path_segment
from .common import snake_case

PROVIDERS = ["github", "ldap", "oidc"]


def view_key(rule: dict[str, Any]) -> tuple:
    """What a listed rule is: provider, group and what it gives; rules cannot change."""
    return (
        rule.get("provider"),
        str(rule.get("group", "")).strip(),
        rule.get("role"),
        rule.get("object"),
        rule.get("objectId"),
        rule.get("level"),
    )


def request_key(body: dict[str, Any]) -> tuple:
    """The same for a creation request, whose object id is sent as id."""
    return (
        body["provider"],
        body["group"].strip(),
        body.get("role"),
        body.get("object"),
        body.get("id"),
        body.get("level"),
    )


def to_result(rule: dict[str, Any]) -> dict[str, Any]:
    return snake_case(rule)


def list_rules(client: ForgeshelfClient) -> list[dict[str, Any]]:
    return client.request("GET", "/group-rules") or []


def create_rule(client: ForgeshelfClient, body: dict[str, Any]) -> dict[str, Any]:
    return client.request("POST", "/group-rules", body)


def delete_rule(client: ForgeshelfClient, rule_id: str) -> None:
    client.request("DELETE", f"/group-rules/{path_segment(rule_id)}")
