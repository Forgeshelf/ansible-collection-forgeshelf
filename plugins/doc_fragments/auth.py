from __future__ import annotations


class ModuleDocFragment:
    DOCUMENTATION = r"""
options:
  url:
    description:
      - Address of the Forgeshelf server, such as V(https://packages.example.org).
      - The API is reached under C(/api/v1). Plain HTTP is accepted, with a warning
        unless the host is the loopback.
    type: str
    required: true
  api_username:
    description:
      - Account used to sign in, with O(api_password).
      - It needs C(maintain) on what the module changes, or the C(admin) role.
    type: str
  api_password:
    description:
      - Password of O(api_username).
    type: str
  api_token:
    description:
      - Token used instead of O(api_username) and O(api_password), no sign-in needed.
      - An API token (C(fsa_...), Forgeshelf 0.3.0 and later), limited to its scope
        and its creator's permissions, or the JWT of a signed-in session.
      - An API token cannot create accounts or set passwords.
    type: str
  validate_certs:
    description:
      - Check the TLS certificate of the server.
    type: bool
    default: true
  timeout:
    description:
      - Timeout of each HTTP request, in seconds.
    type: int
    default: 30
requirements:
  - A Forgeshelf server reachable from the host running the module.
notes:
  - Every module of the collection belongs to the C(forgeshelf.forgeshelf.forgeshelf)
    action group, so these options can be set once with C(module_defaults).
"""
