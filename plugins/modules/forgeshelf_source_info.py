#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_source_info
short_description: List the sources of a Forgeshelf server
description:
  - Returns the sources of a Forgeshelf server, optionally filtered.
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  forge:
    description:
      - Only the sources of the forge of that name.
    type: str
  owner:
    description:
      - Only the sources of that owner, compared without regard to case.
    type: str
  repo:
    description:
      - Only the sources of that repository, compared without regard to case;
        a V(.git) suffix is removed.
    type: str
"""

EXAMPLES = r"""
- name: "List the sources"
  forgeshelf.forgeshelf.forgeshelf_source_info:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
  register: "forgeshelf_sources"
"""

RETURN = r"""
sources:
  description: The sources, as M(forgeshelf.forgeshelf.forgeshelf_source) returns them.
  returned: always
  type: list
  elements: dict
forges:
  description: The forges of the server, GitHub first.
  returned: always
  type: list
  elements: dict
  sample:
    - id: "0193a5b4-0000-7000-8000-000000000001"
      name: "GitHub"
      kind: "github"
      web_url: "https://github.com"
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client import (
    ForgeshelfClientError,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.common import (
    AUTH_ARGUMENT_SPEC,
    client_from_module,
    snake_case,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.source import (
    find_forge,
    list_forges,
    list_sources,
    normalize_name,
    to_result,
)


def run(module, client):
    params = module.params
    forges = list_forges(client)
    sources = list_sources(client)
    if params["forge"] is not None:
        forge = find_forge(forges, params["forge"])
        if forge is None:
            module.fail_json(msg=f"Unknown forge {params['forge']!r}")
        sources = [s for s in sources if s.get("forgeId") == forge["id"]]
    owner, repo = normalize_name(params["owner"] or "", params["repo"] or "")
    for option, wanted in (("owner", owner), ("repo", repo)):
        if params[option] is not None:
            sources = [s for s in sources if str(s.get(option, "")).lower() == wanted.lower()]
    return dict(
        changed=False,
        sources=[to_result(s, forges) for s in sources],
        forges=[snake_case(f) for f in forges],
    )


def main():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(forge=dict(type="str"), owner=dict(type="str"), repo=dict(type="str"))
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
