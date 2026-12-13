"""Sources (/api/v1/sources): watched repositories and their selection rules."""

from __future__ import annotations

import re
from typing import Any

from .client import ForgeshelfClient, path_segment
from .common import snake_case

FORMATS = ["alpine", "apk", "appimage", "arch", "deb", "rpm"]

MAX_KEPT_RELEASES = 1000
MIN_POLL_INTERVAL = 300
MAX_POLL_INTERVAL = 7 * 24 * 3600
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_ARCHITECTURE = re.compile(r"[A-Za-z0-9_]{1,32}")

# Module option -> API field, for the rules a source can change.
RULE_FIELDS = {
    "enabled": "enabled",
    "formats": "formats",
    "architectures": "architectures",
    "include_pattern": "includePattern",
    "exclude_pattern": "excludePattern",
    "keep_releases": "keepReleases",
    "include_prereleases": "includePrereleases",
    "poll_interval": "pollIntervalSecs",
}

# Values of a new source for the options left unset, as the server sets them.
CREATE_DEFAULTS = {
    "enabled": True,
    "architectures": [],
    "includePattern": None,
    "excludePattern": None,
    "keepReleases": None,
    "includePrereleases": False,
    "pollIntervalSecs": 3600,
}


def normalize_name(owner: str, repo: str) -> tuple[str, str]:
    """Owner and repository as the server stores them."""
    repo = repo.strip()
    while repo.endswith(".git"):
        repo = repo[: -len(".git")]
    return owner.strip(), repo


def invalid_options(params: dict[str, Any]) -> str | None:
    """What the server would refuse in these options, checked before any
    change so that check mode does not report one."""
    owner, repo = normalize_name(params.get("owner") or "", params.get("repo") or "")
    if params.get("owner") is not None and (
        len(owner) > 255 or not all(_NAME.fullmatch(part) for part in owner.split("/"))
    ):
        return "owner must be names of letters, digits, dots, dashes and underscores"
    if params.get("repo") is not None and not _NAME.fullmatch(repo):
        return "repo must be a name of letters, digits, dots, dashes and underscores"
    keep = params.get("keep_releases")
    if keep is not None and not 0 <= keep <= MAX_KEPT_RELEASES:
        return f"keep_releases must be between 0 (no limit) and {MAX_KEPT_RELEASES}"
    interval = params.get("poll_interval")
    if interval is not None and not MIN_POLL_INTERVAL <= interval <= MAX_POLL_INTERVAL:
        return f"poll_interval must be between {MIN_POLL_INTERVAL} and {MAX_POLL_INTERVAL}"
    for architecture in _list(params.get("architectures")):
        if not _ARCHITECTURE.fullmatch(architecture):
            return "architectures must be names like amd64 or aarch64"
    return None


def _list(values) -> list[str]:
    return sorted({v.strip() for v in values or [] if v and v.strip()})


def _pattern(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


def normalize_rules(rules: dict[str, Any]) -> dict[str, Any]:
    """API rule fields in the form the server stores them."""
    return {
        "enabled": bool(rules["enabled"]),
        "formats": _list(rules["formats"]),
        "architectures": _list(rules["architectures"]),
        "includePattern": _pattern(rules["includePattern"]),
        "excludePattern": _pattern(rules["excludePattern"]),
        "keepReleases": rules["keepReleases"] or None,
        "includePrereleases": bool(rules["includePrereleases"]),
        "pollIntervalSecs": int(rules["pollIntervalSecs"]),
    }


def desired_rules(params: dict[str, Any], current: dict[str, Any] | None) -> dict[str, Any]:
    """Rules to send: the options given, the current values for the others."""
    base = CREATE_DEFAULTS if current is None else current
    rules = {field: base.get(field) for field in RULE_FIELDS.values()}
    for option, field in RULE_FIELDS.items():
        if params.get(option) is not None:
            rules[field] = params[option]
    return normalize_rules(rules)


def find_forge(forges: list[dict[str, Any]], name: str | None) -> dict[str, Any] | None:
    """The forge of that name, or the first one (GitHub) when no name is given."""
    if not forges:
        return None
    if name is None or not name.strip():
        return forges[0]
    wanted = name.strip().lower()
    for forge in forges:
        if str(forge.get("name", "")).lower() == wanted:
            return forge
    return None


def find_source(
    sources: list[dict[str, Any]], forge_id: str, owner: str, repo: str
) -> dict[str, Any] | None:
    """The source of that repository: the exact name first, as the server is
    case-sensitive, then the same name in another case."""
    owner, repo = normalize_name(owner, repo)
    candidates = [s for s in sources if s.get("forgeId") == forge_id]
    for source in candidates:
        if (source.get("owner"), source.get("repo")) == (owner, repo):
            return source
    for source in candidates:
        if (
            str(source.get("owner", "")).lower() == owner.lower()
            and str(source.get("repo", "")).lower() == repo.lower()
        ):
            return source
    return None


def to_result(source: dict[str, Any], forges: list[dict[str, Any]]) -> dict[str, Any]:
    """A source as modules return it: snake_case keys and the forge name."""
    result = snake_case(source)
    result["poll_interval"] = result.pop("poll_interval_secs", None)
    names = {f.get("id"): f.get("name") for f in forges}
    result["forge"] = names.get(source.get("forgeId"))
    return result


def list_forges(client: ForgeshelfClient) -> list[dict[str, Any]]:
    return client.request("GET", "/forges") or []


def list_sources(client: ForgeshelfClient) -> list[dict[str, Any]]:
    return client.request("GET", "/sources") or []


def create_source(
    client: ForgeshelfClient, forge: str, owner: str, repo: str, rules: dict[str, Any]
) -> dict[str, Any]:
    body = dict(rules, forge=forge, owner=owner, repo=repo)
    return client.request("POST", "/sources", body)


def update_source(
    client: ForgeshelfClient, source_id: str, owner: str, repo: str, rules: dict[str, Any]
) -> dict[str, Any]:
    body = dict(rules, owner=owner, repo=repo)
    return client.request("PUT", f"/sources/{path_segment(source_id)}", body)


def delete_source(client: ForgeshelfClient, source_id: str) -> None:
    client.request("DELETE", f"/sources/{path_segment(source_id)}")
