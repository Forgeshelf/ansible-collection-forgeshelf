#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_environment_info
short_description: List the environments of Forgeshelf shelves
description:
  - Returns the environments of the shelves of a Forgeshelf server, with their
    last versions, optionally for one shelf.
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  format:
    description:
      - Only the shelves of that format.
    type: str
    choices: ["alpine", "appimage", "apt", "arch", "fdroid", "rpm"]
  slug:
    description:
      - Only the shelves of that slug.
    type: str
"""

EXAMPLES = r"""
- name: "List the environments of the internal apt shelf"
  forgeshelf.forgeshelf.forgeshelf_environment_info:
    url: "https://packages.example.org"
    api_token: "{{ forgeshelf_token }}"
    format: "apt"
    slug: "internal"
  register: "forgeshelf_internal_environments"
"""

RETURN = r"""
environments:
  description: The environments, as M(forgeshelf.forgeshelf.forgeshelf_environment) returns them.
  returned: always
  type: list
  elements: dict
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
    list_environments,
    to_result,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.shelf import (
    SHELF_FORMATS,
    list_shelves,
)


def run(module, client):
    params = module.params
    shelves = list_shelves(client)
    if params["format"] is not None:
        shelves = [s for s in shelves if s.get("format") == params["format"]]
    if params["slug"] is not None:
        shelves = [s for s in shelves if s.get("slug") == params["slug"].strip()]
    environments = []
    for shelf in shelves:
        environments.extend(to_result(e, shelf) for e in list_environments(client, shelf["id"]))
    return dict(changed=False, environments=environments)


def main():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(format=dict(type="str", choices=SHELF_FORMATS), slug=dict(type="str"))
    module = AnsibleModule(
        argument_spec=spec,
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
