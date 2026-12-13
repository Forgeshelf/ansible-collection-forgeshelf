#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_shelf_info
short_description: List the shelves of a Forgeshelf server
description:
  - Returns the shelves of a Forgeshelf server with their sources, signing key
    and channels, optionally filtered.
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
- name: "List the apt shelves"
  forgeshelf.forgeshelf.forgeshelf_shelf_info:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    format: "apt"
  register: "forgeshelf_apt_shelves"
"""

RETURN = r"""
shelves:
  description: The shelves, as M(forgeshelf.forgeshelf.forgeshelf_shelf) returns them.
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
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.shelf import (
    SHELF_FORMATS,
    list_shelves,
    to_result,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.source import (
    list_forges,
)


def run(module, client):
    params = module.params
    forges = list_forges(client)
    shelves = list_shelves(client)
    if params["format"] is not None:
        shelves = [s for s in shelves if s.get("format") == params["format"]]
    if params["slug"] is not None:
        shelves = [s for s in shelves if s.get("slug") == params["slug"].strip()]
    return dict(changed=False, shelves=[to_result(s, forges) for s in shelves])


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
