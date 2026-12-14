#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_user
short_description: Manage the user accounts of a Forgeshelf server and their grants
description:
  - Creates or updates a local account of a Forgeshelf server, its role and
    the grants given to it by hand.
  - Accounts cannot be deleted, only disabled with O(disabled).
  - Accounts from an identity provider (OIDC, GitHub, LDAP) are created when
    they first sign in; the module can update them.
  - The server never returns passwords, so the module cannot tell whether one
    changed; see O(update_password).
  - Options left unset keep their current value. Requires the C(admin) role
    or the C(admin) level on the instance. An API token needs that level in
    its scope, and cannot create accounts nor set passwords.
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  username:
    description:
      - Name the account signs in with, 1 to 64 letters, digits, dots, dashes
        and underscores. Case-sensitive.
    type: str
    required: true
  display_name:
    description:
      - Name shown in the interface, 1 to 100 characters. The username by default
        for a new account.
    type: str
  password:
    description:
      - Password, 8 to 1024 characters. Required to create an account.
    type: str
  update_password:
    description:
      - V(on_create) sets O(password) only when the account is created.
        V(always) sets it on every run, which then always reports a change.
    type: str
    choices: ["always", "on_create"]
    default: "on_create"
  role:
    description:
      - V(admin) may do everything, V(user) only what its grants allow.
        V(user) for a new account.
      - The account the module signs in with, or the creator of its API token,
        cannot remove its own V(admin) role nor disable itself, and the last
        active administrator stays.
    type: str
    choices: ["admin", "user"]
  role_pinned:
    description:
      - Keep the role set here against the group rules of identity providers.
    type: bool
  disabled:
    description:
      - A disabled account cannot sign in, and its read and API tokens stop working.
    type: bool
  grants:
    description:
      - Grants given by hand, replacing the current ones; those from the group
        rules of identity providers stay. An empty list removes them all.
      - Several grants on one object keep the highest level.
    type: list
    elements: dict
    suboptions:
      object:
        description:
          - What the grant covers; a grant on the instance covers every shelf and source.
        type: str
        required: true
        choices: ["instance", "shelf", "source"]
      level:
        description:
          - V(read) sees, V(maintain) changes, V(admin) also manages visibility and grants.
            A higher level implies the lower ones.
        type: str
        required: true
        choices: ["read", "maintain", "admin"]
      format:
        description:
          - Format of the shelf, for O(grants[].object=shelf).
        type: str
        choices: ["alpine", "appimage", "apt", "arch", "fdroid", "rpm"]
      slug:
        description:
          - Slug of the shelf, for O(grants[].object=shelf).
        type: str
      forge:
        description:
          - Forge of the source, for O(grants[].object=source); the first forge,
            GitHub, by default.
        type: str
      owner:
        description:
          - Owner of the repository of the source, for O(grants[].object=source).
        type: str
      repo:
        description:
          - Name of the repository of the source, for O(grants[].object=source).
        type: str
"""

EXAMPLES = r"""
- name: "A maintainer of the internal shelf"
  forgeshelf.forgeshelf.forgeshelf_user:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    username: "alice"
    display_name: "Alice"
    password: "{{ vault_alice_password }}"
    grants:
      - object: "instance"
        level: "read"
      - object: "shelf"
        format: "apt"
        slug: "internal"
        level: "admin"

- name: "Disable an account"
  forgeshelf.forgeshelf.forgeshelf_user:
    url: "https://packages.example.org"
    api_token: "{{ forgeshelf_token }}"
    username: "bob"
    disabled: true
"""

RETURN = r"""
user:
  description: The account after the change, without its password.
  returned: always
  type: dict
  sample:
    id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f63"
    username: "alice"
    display_name: "Alice"
    role: "user"
    disabled_at: null
    created_at: "2026-12-13T10:00:00Z"
    provider: null
    has_password: true
    role_pinned: false
    external_subject: null
    grants:
      - object: "instance"
        level: "read"
        origin: "local"
      - object: "shelf"
        id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f61"
        level: "admin"
        origin: "local"
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client import (
    ForgeshelfClientError,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.common import (
    AUTH_ARGUMENT_SPEC,
    client_from_module,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.shelf import (
    SHELF_FORMATS,
    find_shelf,
    list_shelves,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.source import (
    find_forge,
    find_source,
    list_forges,
    list_sources,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.user import (
    LEVELS,
    MAX_PASSWORD_LEN,
    MIN_PASSWORD_LEN,
    OBJECTS,
    ROLES,
    create_user,
    find_user,
    list_users,
    local_grants,
    normalize_grants,
    set_grants,
    to_result,
    update_user,
    valid_display_name,
    valid_password,
    valid_username,
)

SHELF_FIELDS = ("format", "slug")
SOURCE_FIELDS = ("forge", "owner", "repo")


def argument_spec():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(
        username=dict(type="str", required=True),
        display_name=dict(type="str"),
        password=dict(type="str", no_log=True),
        update_password=dict(type="str", choices=["always", "on_create"], default="on_create", no_log=False),
        role=dict(type="str", choices=ROLES),
        role_pinned=dict(type="bool"),
        disabled=dict(type="bool"),
        grants=dict(
            type="list",
            elements="dict",
            options=dict(
                object=dict(type="str", required=True, choices=OBJECTS),
                level=dict(type="str", required=True, choices=LEVELS),
                format=dict(type="str", choices=SHELF_FORMATS),
                slug=dict(type="str"),
                forge=dict(type="str"),
                owner=dict(type="str"),
                repo=dict(type="str"),
            ),
        ),
    )
    return spec


def check_options(module):
    params = module.params
    params["username"] = params["username"].strip()
    if not valid_username(params["username"]):
        module.fail_json(msg="username must be 1 to 64 letters, digits, dots, dashes or underscores")
    if params["display_name"] is not None and not valid_display_name(params["display_name"]):
        module.fail_json(msg="display_name must be 1 to 100 characters")
    if params["password"] is not None and not valid_password(params["password"]):
        module.fail_json(msg=f"password must be {MIN_PASSWORD_LEN} to {MAX_PASSWORD_LEN} characters")
    for grant in params["grants"] or []:
        given = {f for f in SHELF_FIELDS + SOURCE_FIELDS if grant[f] is not None}
        allowed = {"instance": set(), "shelf": set(SHELF_FIELDS), "source": set(SOURCE_FIELDS)}[grant["object"]]
        if given - allowed:
            module.fail_json(msg=f"{', '.join(sorted(given - allowed))} do not apply to a grant on {grant['object']}")
        if grant["object"] == "shelf" and not (grant["format"] and grant["slug"]):
            module.fail_json(msg="a grant on a shelf needs its format and slug")
        if grant["object"] == "source" and not (grant["owner"] and grant["repo"]):
            module.fail_json(msg="a grant on a source needs its owner and repo")


def check_signed_in_account(module, user, body, updated):
    params = module.params
    token = params.get("api_token") or ""
    if token.startswith("fsa_") and params["password"] is not None and (user is None or params["update_password"] == "always"):
        module.fail_json(msg="An API token cannot create accounts nor set passwords: sign in with api_username and api_password")
    own = user is not None and params.get("api_username") is not None and params["api_username"].strip() == user.get("username")
    if own and updated and (body["role"] != "admin" or body["disabled"]):
        module.fail_json(msg="The account the module signs in with can only update itself while it stays an active admin")


def desired_grants(module, client):
    """The grants option as the server takes them, with the ids of their shelves and sources."""
    wanted = module.params["grants"]
    shelves = list_shelves(client) if any(g["object"] == "shelf" for g in wanted) else []
    has_sources = any(g["object"] == "source" for g in wanted)
    forges = list_forges(client) if has_sources else []
    sources = list_sources(client) if has_sources else []
    grants, missing = [], []
    for g in wanted:
        if g["object"] == "instance":
            grants.append({"object": "instance", "level": g["level"]})
            continue
        if g["object"] == "shelf":
            target = find_shelf(shelves, g["format"], g["slug"].strip())
            name = f"shelf {g['format']}/{g['slug'].strip()}"
        else:
            forge = find_forge(forges, g["forge"])
            target = find_source(sources, forge["id"], g["owner"], g["repo"]) if forge else None
            name = f"source {g['forge'] or 'default forge'}:{g['owner']}/{g['repo']}"
        if target is None:
            missing.append(name)
        else:
            grants.append({"object": g["object"], "id": target["id"], "level": g["level"]})
    if missing and not module.check_mode:
        module.fail_json(msg=f"Unknown {', '.join(missing)}")
    if missing:
        module.warn(f"Unknown {', '.join(missing)}, expected to be created by an earlier task")
    return normalize_grants(grants), bool(missing)


def current_update(user):
    return {
        "displayName": str(user.get("displayName", "")).strip(),
        "role": user.get("role"),
        "disabled": user.get("disabledAt") is not None,
        "rolePinned": bool(user.get("rolePinned")),
    }


def desired_update(params, current):
    body = dict(current)
    if params["display_name"] is not None:
        body["displayName"] = params["display_name"].strip()
    if params["role"] is not None:
        body["role"] = params["role"]
    if params["disabled"] is not None:
        body["disabled"] = params["disabled"]
    if params["role_pinned"] is not None:
        body["rolePinned"] = params["role_pinned"]
    return body


def simulated(user, body, grants):
    after = dict(user)
    after.update(
        displayName=body["displayName"],
        role=body["role"],
        rolePinned=body["rolePinned"],
        disabledAt=None if not body["disabled"] else (user.get("disabledAt") or "(now)"),
    )
    if grants is not None:
        kept = [g for g in user.get("grants") or [] if g.get("origin") not in (None, "local")]
        after["grants"] = [dict(g, origin="local") for g in grants] + kept
    return after


def run(module, client):
    params = module.params
    check_options(module)
    user = find_user(list_users(client), params["username"])
    grants, pending = desired_grants(module, client) if params["grants"] is not None else (None, False)

    if user is None:
        if params["password"] is None:
            module.fail_json(msg="password is required to create an account")
        new = {
            "id": None, "username": params["username"], "displayName": params["username"], "role": "user",
            "disabledAt": None, "rolePinned": False, "grants": [], "hasPassword": True, "provider": None,
        }
        body = desired_update(params, current_update(new))
        check_signed_in_account(module, None, body, False)
        if module.check_mode:
            after = simulated(new, body, grants)
            return dict(changed=True, user=to_result(after), diff=dict(before={}, after=to_result(after)))
        created = create_user(client, {
            "username": params["username"],
            "displayName": body["displayName"],
            "password": params["password"],
            "role": body["role"],
        })
        after = created
        if body["disabled"] or body["rolePinned"]:
            after = update_user(client, created["id"], body)
        if grants:
            after = set_grants(client, created["id"], grants)
        return dict(changed=True, user=to_result(after), diff=dict(before={}, after=to_result(after)))

    current = current_update(user)
    body = desired_update(params, current)
    send_password = params["password"] is not None and params["update_password"] == "always"
    update_changed = body != current or send_password
    check_signed_in_account(module, user, body, update_changed)
    grants_changed = grants is not None and (grants != local_grants(user) or pending)
    if not update_changed and not grants_changed:
        return dict(changed=False, user=to_result(user))

    if module.check_mode:
        after = simulated(user, body, grants if grants_changed else None)
    else:
        after = user
        if update_changed:
            request = dict(body)
            if send_password:
                request["password"] = params["password"]
            if request["rolePinned"] == current["rolePinned"]:
                del request["rolePinned"]
            after = update_user(client, user["id"], request)
        if grants_changed:
            after = set_grants(client, user["id"], grants)
    return dict(changed=True, user=to_result(after), diff=dict(before=to_result(user), after=to_result(after)))


def main():
    module = AnsibleModule(
        argument_spec=argument_spec(),
        required_together=[("api_username", "api_password")],
        required_one_of=[("api_token", "api_username")],
        mutually_exclusive=[("api_token", "api_username")],
        supports_check_mode=True,
    )
    try:
        result = run(module, client_from_module(module))
    except (ForgeshelfClientError, ValueError) as e:
        module.fail_json(msg=str(e))
    module.exit_json(**result)


if __name__ == "__main__":
    main()
