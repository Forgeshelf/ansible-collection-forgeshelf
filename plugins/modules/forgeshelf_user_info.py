#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_user_info
short_description: List the user accounts of a Forgeshelf server
description:
  - Returns the accounts of a Forgeshelf server with their role and grants,
    without their passwords. Requires the C(admin) role or the C(admin) level
    on the instance.
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  username:
    description:
      - Only the account of that name.
    type: str
"""

EXAMPLES = r"""
- name: "List the accounts"
  forgeshelf.forgeshelf.forgeshelf_user_info:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
  register: "forgeshelf_accounts"
"""

RETURN = r"""
users:
  description: The accounts, as M(forgeshelf.forgeshelf.forgeshelf_user) returns them.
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
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.user import (
    list_users,
    to_result,
)


def run(module, client):
    users = list_users(client)
    if module.params["username"] is not None:
        users = [u for u in users if u.get("username") == module.params["username"].strip()]
    return dict(changed=False, users=[to_result(u) for u in users])


def main():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(username=dict(type="str"))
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
