#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_environment
short_description: Manage the environments of a Forgeshelf shelf
description:
  - Creates or removes an environment of a shelf, a published state pinned
    under a name such as C(prod), which clients use as apt suite
    (C(deb ... /apt prod main)), C(/rpm/prod) or C(/fdroid/prod/repo).
  - A new environment serves at once what its channel publishes, if anything.
  - With O(promote=true), the module also promotes the environment when it
    does not serve the latest snapshot of its channel. Rolling back is left to
    the server's interface or API, as it is an action rather than a state.
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  format:
    description:
      - Format of the shelf.
    type: str
    required: true
    choices: ["alpine", "appimage", "apt", "arch", "fdroid", "rpm"]
  slug:
    description:
      - Slug of the shelf.
    type: str
    required: true
  name:
    description:
      - Name of the environment, 1 to 32 lowercase letters, digits and dashes,
        starting with a letter. Channel and path names (C(stable),
        C(prerelease), C(repo), C(pool), C(dists), C(repodata), C(icons)) are reserved.
    type: str
    required: true
  channel:
    description:
      - Channel the environment is promoted from, V(stable) for a new environment.
      - It cannot change once the environment exists; remove and create it
        again, which clients notice.
    type: str
    choices: ["prerelease", "stable"]
  state:
    description:
      - V(present) creates the environment, V(absent) removes it; its clients then get 404.
    type: str
    choices: ["present", "absent"]
    default: "present"
  promote:
    description:
      - Pin the snapshot its channel publishes now, unless it already serves it.
      - Nothing happens while the channel is not published yet, with a warning.
    type: bool
    default: false
"""

EXAMPLES = r"""
- name: "A production environment of the internal apt shelf"
  forgeshelf.forgeshelf.forgeshelf_environment:
    url: "https://packages.example.org"
    api_token: "{{ forgeshelf_token }}"
    format: "apt"
    slug: "internal"
    name: "prod"

- name: "Promote staging to what the channel publishes now"
  forgeshelf.forgeshelf.forgeshelf_environment:
    url: "https://packages.example.org"
    api_token: "{{ forgeshelf_token }}"
    format: "apt"
    slug: "internal"
    name: "staging"
    promote: true
"""

RETURN = r"""
environment:
  description: The environment after the change, with its last versions, newest first; empty once removed.
  returned: always
  type: dict
  sample:
    id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f64"
    shelf_id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f61"
    format: "apt"
    slug: "internal"
    name: "prod"
    channel: "stable"
    created_at: "2026-12-13T10:00:00Z"
    can_roll_back: false
    versions:
      - id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f65"
        source: "snapshot"
        source_id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f66"
        snapshot_published_at: "2026-12-13T09:58:00Z"
        packages: 4
        promoted_at: "2026-12-13T10:00:00Z"
        promoted_by: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f63"
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client import (
    ForgeshelfClientError,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.common import (
    AUTH_ARGUMENT_SPEC,
    client_from_module,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.environment import (
    CHANNELS,
    channel_published_at,
    create_environment,
    delete_environment,
    find_environment,
    list_environments,
    promote_environment,
    serves_latest,
    to_result,
    valid_name,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.shelf import (
    SHELF_FORMATS,
    find_shelf,
    list_shelves,
)


def argument_spec():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(
        format=dict(type="str", required=True, choices=SHELF_FORMATS),
        slug=dict(type="str", required=True),
        name=dict(type="str", required=True),
        channel=dict(type="str", choices=CHANNELS),
        state=dict(type="str", choices=["present", "absent"], default="present"),
        promote=dict(type="bool", default=False),
    )
    return spec


def run(module, client):
    params = module.params
    params["slug"] = params["slug"].strip()
    params["name"] = params["name"].strip()
    if not valid_name(params["name"]):
        module.fail_json(
            msg="name must be 1 to 32 lowercase letters, digits or dashes, start with a letter, "
            "and not be a channel or path name"
        )
    shelf = find_shelf(list_shelves(client), params["format"], params["slug"])
    if shelf is None:
        if params["state"] == "absent":
            return dict(changed=False, environment={})
        if module.check_mode:
            module.warn(f"Unknown shelf {params['format']}/{params['slug']}, expected to be created by an earlier task")
            return dict(changed=True, environment={})
        module.fail_json(msg=f"Unknown shelf {params['format']}/{params['slug']}")
    environment = find_environment(list_environments(client, shelf["id"]), params["name"])

    if params["state"] == "absent":
        if environment is None:
            return dict(changed=False, environment={})
        if not module.check_mode:
            delete_environment(client, environment["id"])
        return dict(changed=True, environment={}, diff=dict(before=to_result(environment, shelf), after={}))

    if environment is None:
        channel = params["channel"] or "stable"
        if module.check_mode:
            after = {"shelfId": shelf["id"], "name": params["name"], "channel": channel, "versions": []}
            return dict(changed=True, environment=to_result(after, shelf), diff=dict(before={}, after=to_result(after, shelf)))
        created = create_environment(client, shelf["id"], params["name"], channel)
        return dict(changed=True, environment=to_result(created, shelf), diff=dict(before={}, after=to_result(created, shelf)))

    if params["channel"] is not None and environment.get("channel") != params["channel"]:
        module.fail_json(
            msg=f"The environment {params['name']} is promoted from {environment.get('channel')}: "
            "its channel cannot change, remove it first"
        )
    if not params["promote"]:
        return dict(changed=False, environment=to_result(environment, shelf))
    latest = serves_latest(environment, shelf)
    if latest is None:
        module.warn(f"The {environment.get('channel')} channel of {params['format']}/{params['slug']} is not published yet: nothing to promote")
        return dict(changed=False, environment=to_result(environment, shelf))
    if latest:
        return dict(changed=False, environment=to_result(environment, shelf))
    if module.check_mode:
        version = {"source": "snapshot", "snapshotPublishedAt": channel_published_at(environment, shelf)}
        after = dict(environment, versions=[version] + list(environment.get("versions") or []))
    else:
        after = promote_environment(client, environment["id"])
    return dict(
        changed=True,
        environment=to_result(after, shelf),
        diff=dict(before=to_result(environment, shelf), after=to_result(after, shelf)),
    )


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
