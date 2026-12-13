#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_source
short_description: Manage the sources of a Forgeshelf server
description:
  - Creates, updates or removes a source of a Forgeshelf server, the repository
    of a forge whose releases are published as packages, and its selection rules.
  - A source is identified by its forge, owner and repository. The server
    tells names apart by case, so the module looks for the exact name first,
    then for the same name in another case, which it renames.
  - Options left unset keep their current value, or the server default for a
    new source.
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  forge:
    description:
      - Name of the forge, as the server lists it, compared without regard to
        case. The first forge, GitHub, by default.
      - With O(state=absent), a forge the server does not know leaves nothing
        to remove. A source of a forge no longer configured is removed by O(id).
      - A source keeps its forge, and the same repository on another forge is
        another source.
    type: str
  owner:
    description:
      - Owner of the repository, a group and its subgroups for GitLab (V(group/subgroup)).
      - Required unless O(id) is given.
    type: str
  repo:
    description:
      - Name of the repository; a V(.git) suffix is removed, as the server does.
      - Required unless O(id) is given.
    type: str
  id:
    description:
      - Identifier of the source to remove, with O(state=absent). It finds a
        source whatever its forge, even one whose forge is no longer configured.
    type: str
  state:
    description:
      - V(present) creates or updates the source, V(absent) removes it with its releases.
    type: str
    choices: ["present", "absent"]
    default: "present"
  enabled:
    description:
      - Poll the source and publish its packages.
    type: bool
  formats:
    description:
      - Package formats to publish. Required to create a source.
    type: list
    elements: str
    choices: ["alpine", "apk", "appimage", "arch", "deb", "rpm"]
  architectures:
    description:
      - Architectures to publish, such as V(amd64) or V(aarch64); all of them when empty.
    type: list
    elements: str
  include_pattern:
    description:
      - Regular expression the asset names must match. An empty string removes it.
      - The server checks it, with the syntax of the Rust C(regex) crate.
    type: str
  exclude_pattern:
    description:
      - Regular expression of the asset names to leave out. An empty string removes it.
      - The server checks it, with the syntax of the Rust C(regex) crate.
    type: str
  keep_releases:
    description:
      - Number of releases kept, from 1 to 1000. V(0) removes the limit.
    type: int
  include_prereleases:
    description:
      - Publish the prereleases in the prerelease channels.
    type: bool
  poll_interval:
    description:
      - Seconds between two polls of the forge, from 300 to 604800.
    type: int
"""

EXAMPLES = r"""
- name: "Publish the deb and rpm packages of the GitHub CLI"
  forgeshelf.forgeshelf.forgeshelf_source:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    owner: "cli"
    repo: "cli"
    formats: ["deb", "rpm"]
    architectures: ["amd64", "x86_64"]
    keep_releases: 5

- name: "Remove a source"
  forgeshelf.forgeshelf.forgeshelf_source:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    owner: "cli"
    repo: "cli"
    state: "absent"

- name: "Remove a source by its identifier, whatever its forge"
  forgeshelf.forgeshelf.forgeshelf_source:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f60"
    state: "absent"
"""

RETURN = r"""
source:
  description: The source after the change; empty once removed.
  returned: always
  type: dict
  sample:
    id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f60"
    forge: "GitHub"
    forge_id: "0193a5b4-0000-7000-8000-000000000001"
    owner: "cli"
    repo: "cli"
    enabled: true
    formats: ["deb", "rpm"]
    architectures: ["amd64", "x86_64"]
    include_pattern: null
    exclude_pattern: null
    keep_releases: 5
    include_prereleases: false
    poll_interval: 3600
    last_polled_at: "2026-12-13T10:00:00Z"
    last_error: null
    created_at: "2026-12-13T09:00:00Z"
    updated_at: "2026-12-13T09:00:00Z"
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client import (
    ForgeshelfClientError,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.common import (
    AUTH_ARGUMENT_SPEC,
    client_from_module,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.source import (
    FORMATS,
    RULE_FIELDS,
    invalid_options,
    create_source,
    delete_source,
    desired_rules,
    find_forge,
    find_source,
    list_forges,
    list_sources,
    normalize_name,
    normalize_rules,
    to_result,
    update_source,
)


def argument_spec():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(
        forge=dict(type="str"),
        owner=dict(type="str"),
        repo=dict(type="str"),
        id=dict(type="str"),
        state=dict(type="str", choices=["present", "absent"], default="present"),
        enabled=dict(type="bool"),
        formats=dict(type="list", elements="str", choices=FORMATS),
        architectures=dict(type="list", elements="str"),
        include_pattern=dict(type="str"),
        exclude_pattern=dict(type="str"),
        keep_releases=dict(type="int"),
        include_prereleases=dict(type="bool"),
        poll_interval=dict(type="int"),
    )
    return spec


def current_rules(source):
    return normalize_rules({field: source.get(field) for field in RULE_FIELDS.values()})


def remove_by_id(module, client, source_id):
    forges = list_forges(client)
    source = next((s for s in list_sources(client) if s.get("id") == source_id), None)
    if source is None:
        return dict(changed=False, source={})
    if not module.check_mode:
        delete_source(client, source_id)
    return dict(changed=True, source={}, diff=dict(before=to_result(source, forges), after={}))


def run(module, client):
    params = module.params
    if params["id"] is not None:
        if not params["id"].strip():
            module.fail_json(msg="id must not be empty")
        if params["state"] != "absent":
            module.fail_json(msg="id selects a source to remove: use it with state=absent")
        return remove_by_id(module, client, params["id"])
    if not params["owner"] or not params["repo"]:
        module.fail_json(msg="owner and repo are required unless id is given")
    problem = invalid_options(params)
    if problem:
        module.fail_json(msg=problem)
    owner, repo = normalize_name(params["owner"], params["repo"])

    forges = list_forges(client)
    forge = find_forge(forges, params["forge"])
    if forge is None and params["state"] == "absent":
        return dict(changed=False, source={})
    if forge is None:
        names = ", ".join(str(f.get("name")) for f in forges) or "none"
        module.fail_json(msg=f"Unknown forge {params['forge']!r}; the server has: {names}")
    source = find_source(list_sources(client), forge["id"], owner, repo)

    if params["state"] == "absent":
        if source is None:
            return dict(changed=False, source={})
        if not module.check_mode:
            delete_source(client, source["id"])
        return dict(changed=True, source={}, diff=dict(before=to_result(source, forges), after={}))

    if source is None:
        if not params["formats"]:
            module.fail_json(msg="formats is required to create a source")
        rules = desired_rules(params, None)
        if module.check_mode:
            after = dict(rules, forgeId=forge["id"], owner=owner, repo=repo)
            return dict(changed=True, source=to_result(after, forges), diff=dict(before={}, after=to_result(after, forges)))
        created = create_source(client, forge["name"], owner, repo, rules)
        return dict(changed=True, source=to_result(created, forges), diff=dict(before={}, after=to_result(created, forges)))

    current = current_rules(source)
    rules = desired_rules(params, current)
    if rules == current and (source["owner"], source["repo"]) == (owner, repo):
        return dict(changed=False, source=to_result(source, forges))
    after = dict(source, owner=owner, repo=repo, **rules)
    if not module.check_mode:
        after = update_source(client, source["id"], owner, repo, rules)
    return dict(
        changed=True,
        source=to_result(after, forges),
        diff=dict(before=to_result(source, forges), after=to_result(after, forges)),
    )


def main():
    module = AnsibleModule(
        argument_spec=argument_spec(),
        required_together=[("api_username", "api_password")],
        required_one_of=[("api_token", "api_username")],
        mutually_exclusive=[("api_token", "api_username"), ("id", "owner"), ("id", "repo"), ("id", "forge")],
        supports_check_mode=True,
    )
    try:
        client = client_from_module(module)
        result = run(module, client)
    except (ForgeshelfClientError, ValueError) as e:
        module.fail_json(msg=str(e))
    module.exit_json(**result)


if __name__ == "__main__":
    main()
