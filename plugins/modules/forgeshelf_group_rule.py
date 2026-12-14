#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_group_rule
short_description: Manage the group rules of a Forgeshelf server
description:
  - Adds or removes a rule that gives the members of an identity provider's
    group the C(admin) role or a grant. Rules apply at the next sign-in.
  - A rule cannot change; it is found by its provider, group and what it
    gives. To change what a group gets, remove the old rule and add the new one.
  - Requires the C(admin) role or the C(admin) level on the instance.
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  provider:
    description:
      - Identity provider the group comes from. Required unless O(id) is given.
    type: str
    choices: ["github", "ldap", "oidc"]
  group:
    description:
      - Group as the provider sends it, 1 to 200 characters. Required unless O(id) is given.
    type: str
  id:
    description:
      - Identifier of a rule to remove, with O(state=absent), such as one whose
        shelf or source is gone and can no longer be named.
    type: str
  state:
    description:
      - V(present) adds the rule, V(absent) removes it, with its duplicates.
    type: str
    choices: ["present", "absent"]
    default: "present"
  role:
    description:
      - V(admin) gives the members the C(admin) role. Mutually exclusive with O(object).
    type: str
    choices: ["admin"]
  object:
    description:
      - What the grant covers; a grant on the instance covers every shelf and source.
    type: str
    choices: ["instance", "shelf", "source"]
  level:
    description:
      - Level of the grant, required with O(object).
    type: str
    choices: ["read", "maintain", "admin"]
  format:
    description:
      - Format of the shelf, for O(object=shelf).
    type: str
    choices: ["alpine", "appimage", "apt", "arch", "fdroid", "rpm"]
  slug:
    description:
      - Slug of the shelf, for O(object=shelf).
    type: str
  forge:
    description:
      - Forge of the source, for O(object=source); the first forge, GitHub, by default.
    type: str
  owner:
    description:
      - Owner of the repository of the source, for O(object=source).
    type: str
  repo:
    description:
      - Name of the repository of the source, for O(object=source).
    type: str
"""

EXAMPLES = r"""
- name: "Members of the ops group are administrators"
  forgeshelf.forgeshelf.forgeshelf_group_rule:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    provider: "oidc"
    group: "ops"
    role: "admin"

- name: "Members of the dev group maintain the internal shelf"
  forgeshelf.forgeshelf.forgeshelf_group_rule:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    provider: "github"
    group: "example-org/dev"
    object: "shelf"
    format: "apt"
    slug: "internal"
    level: "maintain"
"""

RETURN = r"""
rule:
  description: The rule; empty once removed.
  returned: always
  type: dict
  sample:
    id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f67"
    provider: "github"
    group: "example-org/dev"
    object: "shelf"
    object_id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f61"
    level: "maintain"
    created_at: "2026-12-13T10:00:00Z"
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client import (
    ForgeshelfClientError,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.common import (
    AUTH_ARGUMENT_SPEC,
    client_from_module,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.group_rule import (
    PROVIDERS,
    create_rule,
    delete_rule,
    list_rules,
    request_key,
    to_result,
    view_key,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.shelf import (
    SHELF_FORMATS,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.target import (
    LEVELS,
    OBJECTS,
    Targets,
    misplaced_fields,
)


def argument_spec():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(
        provider=dict(type="str", choices=PROVIDERS),
        group=dict(type="str"),
        id=dict(type="str"),
        state=dict(type="str", choices=["present", "absent"], default="present"),
        role=dict(type="str", choices=["admin"]),
        object=dict(type="str", choices=OBJECTS),
        level=dict(type="str", choices=LEVELS),
        format=dict(type="str", choices=SHELF_FORMATS),
        slug=dict(type="str"),
        forge=dict(type="str"),
        owner=dict(type="str"),
        repo=dict(type="str"),
    )
    return spec


def check_options(module):
    params = module.params
    if params["provider"] is None or params["group"] is None:
        module.fail_json(msg="provider and group are required unless id is given")
    params["group"] = params["group"].strip()
    if not 1 <= len(params["group"]) <= 200:
        module.fail_json(msg="group must be 1 to 200 characters")
    if params["role"] is None and params["object"] is None:
        module.fail_json(msg="A rule gives either role=admin or a grant (object and level)")
    if params["object"] is not None:
        if params["level"] is None:
            module.fail_json(msg="level is required with object")
        problem = misplaced_fields(params)
        if problem:
            module.fail_json(msg=problem)
    elif any(params[f] is not None for f in ("level", "format", "slug", "forge", "owner", "repo")):
        module.fail_json(msg="level, format, slug, forge, owner and repo go with object, not role")


def desired_request(module, client):
    """The creation request, or None when the shelf or source is not known (check mode only)."""
    params = module.params
    body = {"provider": params["provider"], "group": params["group"]}
    if params["role"] is not None:
        return dict(body, role="admin")
    body.update(object=params["object"], level=params["level"])
    if params["object"] == "instance":
        return body
    target_id, name = Targets(client).resolve(params)
    if target_id is None:
        if params["state"] == "absent":
            return None
        if module.check_mode:
            module.warn(f"Unknown {name}, expected to be created by an earlier task")
            return None
        module.fail_json(msg=f"Unknown {name}")
    return dict(body, id=target_id)


def remove_by_id(module, client, rule_id):
    rule = next((r for r in list_rules(client) if str(r.get("id", "")).lower() == rule_id), None)
    if rule is None:
        return dict(changed=False, rule={})
    if not module.check_mode:
        delete_rule(client, rule["id"])
    return dict(changed=True, rule={}, diff=dict(before=to_result(rule), after={}))


def run(module, client):
    params = module.params
    if params["id"] is not None:
        if not params["id"].strip():
            module.fail_json(msg="id must not be empty")
        if params["state"] != "absent":
            module.fail_json(msg="id selects a rule to remove: use it with state=absent")
        return remove_by_id(module, client, params["id"].strip().lower())
    check_options(module)
    body = desired_request(module, client)
    if body is None:
        return dict(changed=params["state"] == "present", rule={})
    matches = [r for r in list_rules(client) if view_key(r) == request_key(body)]

    if params["state"] == "absent":
        if not matches:
            return dict(changed=False, rule={})
        if not module.check_mode:
            for rule in matches:
                delete_rule(client, rule["id"])
        return dict(changed=True, rule={}, diff=dict(before=to_result(matches[0]), after={}))

    if matches:
        return dict(changed=False, rule=to_result(matches[0]))
    if module.check_mode:
        after = {k: v for k, v in body.items() if k != "id"}
        if "id" in body:
            after["objectId"] = body["id"]
        return dict(changed=True, rule=to_result(after), diff=dict(before={}, after=to_result(after)))
    created = create_rule(client, body)
    return dict(changed=True, rule=to_result(created), diff=dict(before={}, after=to_result(created)))


def main():
    module = AnsibleModule(
        argument_spec=argument_spec(),
        required_together=[("api_username", "api_password")],
        required_one_of=[("api_token", "api_username")],
        mutually_exclusive=[
            ("api_token", "api_username"),
            ("role", "object"),
            ("id", "provider"),
            ("id", "group"),
            ("id", "role"),
            ("id", "object"),
            ("id", "level"),
            ("id", "format"),
            ("id", "slug"),
            ("id", "forge"),
            ("id", "owner"),
            ("id", "repo"),
        ],
        supports_check_mode=True,
    )
    try:
        result = run(module, client_from_module(module))
    except (ForgeshelfClientError, ValueError) as e:
        module.fail_json(msg=str(e))
    module.exit_json(**result)


if __name__ == "__main__":
    main()
