#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_group_rule_info
short_description: List the group rules of a Forgeshelf server
description:
  - Returns the rules that give the members of identity provider groups a role
    or a grant. Requires the C(admin) role or the C(admin) level on the instance.
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  provider:
    description:
      - Only the rules of that provider.
    type: str
    choices: ["github", "ldap", "oidc"]
  group:
    description:
      - Only the rules of that group.
    type: str
"""

EXAMPLES = r"""
- name: "List the rules of the OIDC groups"
  forgeshelf.forgeshelf.forgeshelf_group_rule_info:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    provider: "oidc"
  register: "forgeshelf_oidc_rules"
"""

RETURN = r"""
rules:
  description: The rules, as M(forgeshelf.forgeshelf.forgeshelf_group_rule) returns them.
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
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.group_rule import (
    PROVIDERS,
    list_rules,
    to_result,
)


def run(module, client):
    params = module.params
    rules = list_rules(client)
    if params["provider"] is not None:
        rules = [r for r in rules if r.get("provider") == params["provider"]]
    if params["group"] is not None:
        rules = [r for r in rules if str(r.get("group", "")).strip() == params["group"].strip()]
    return dict(changed=False, rules=[to_result(r) for r in rules])


def main():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(provider=dict(type="str", choices=PROVIDERS), group=dict(type="str"))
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
