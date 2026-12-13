#!/usr/bin/python
from __future__ import annotations

DOCUMENTATION = r"""
---
module: forgeshelf_notification
short_description: Manage the notification channels of a Forgeshelf server
description:
  - Creates, updates or removes a channel that announces new releases, a
    webhook, an ntfy topic or email recipients.
  - A channel is found by its name, or by O(id). The server allows several
    channels of the same name; the module then requires O(id).
  - Options left unset keep their current value.
  - The server never returns the webhook secret nor the ntfy token, so the
    module cannot tell whether they changed; see O(update_secrets).
version_added: "0.1.0"
author:
  - Clément Hubert (@plopoyop)
extends_documentation_fragment:
  - forgeshelf.forgeshelf.auth
options:
  name:
    description:
      - Name of the channel, 1 to 100 characters. Required unless O(id) is given.
      - With O(id), the new name of the channel.
    type: str
  id:
    description:
      - Identifier of the channel, to update or remove one whose name is not unique.
      - A channel is never created from an O(id).
    type: str
  state:
    description:
      - V(present) creates or updates the channel, V(absent) removes it.
    type: str
    choices: ["present", "absent"]
    default: "present"
  kind:
    description:
      - Where the channel delivers. Required to create a channel.
      - Changing it replaces the target; the options of the new kind are then required.
    type: str
    choices: ["email", "ntfy", "webhook"]
  webhook_url:
    description:
      - Address the webhook POSTs a JSON announcement to, http or https.
    type: str
  secret:
    description:
      - Key the webhook signs its requests with (HMAC-SHA256). An empty string removes it.
    type: str
  server:
    description:
      - Address of the ntfy server, http or https.
    type: str
  topic:
    description:
      - ntfy topic, 1 to 64 letters, digits, dashes and underscores.
    type: str
  token:
    description:
      - Access token of the ntfy topic. An empty string removes it.
    type: str
  to:
    description:
      - Email recipients, 1 to 20. Delivery needs SMTP configured on the server.
      - The module only checks their basic form; the server checks them fully.
    type: list
    elements: str
  enabled:
    description:
      - Whether the channel announces releases. V(true) for a new channel.
    type: bool
  include_prereleases:
    description:
      - Also announce prereleases. V(false) for a new channel.
    type: bool
  sources:
    description:
      - Sources whose releases are announced; an empty list announces every source,
        the default for a new channel. They must exist.
      - When unset, a change to a channel whose sources were all deleted fails
        rather than announcing every source.
    type: list
    elements: dict
    suboptions:
      forge:
        description:
          - Name of the forge of the source; the first forge, GitHub, by default.
        type: str
      owner:
        description:
          - Owner of the repository.
        type: str
        required: true
      repo:
        description:
          - Name of the repository.
        type: str
        required: true
  update_secrets:
    description:
      - V(on_create) sends O(secret) or O(token) only when the channel has none,
        or when its kind changes. V(always) sends it on every run, which then
        always reports a change.
      - Removing a secret with an empty string works in both modes.
    type: str
    choices: ["always", "on_create"]
    default: "on_create"
"""

EXAMPLES = r"""
- name: "Announce the releases of two sources on ntfy"
  forgeshelf.forgeshelf.forgeshelf_notification:
    url: "https://packages.example.org"
    api_username: "admin"
    api_password: "{{ vault_forgeshelf_password }}"
    name: "Releases"
    kind: "ntfy"
    server: "https://ntfy.sh"
    topic: "example-releases"
    token: "{{ vault_ntfy_token }}"
    sources:
      - owner: "cli"
        repo: "cli"

- name: "Rotate the webhook secret"
  forgeshelf.forgeshelf.forgeshelf_notification:
    url: "https://packages.example.org"
    api_token: "{{ forgeshelf_token }}"
    name: "Deployments"
    kind: "webhook"
    webhook_url: "https://hooks.example.org/forgeshelf"
    secret: "{{ vault_webhook_secret }}"
    update_secrets: "always"
"""

RETURN = r"""
notification:
  description: The channel after the change; empty once removed. Secrets are never returned.
  returned: always
  type: dict
  sample:
    id: "0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f62"
    name: "Releases"
    target:
      kind: "ntfy"
      server: "https://ntfy.sh"
      topic: "example-releases"
      has_token: true
    enabled: true
    include_prereleases: false
    source_ids: ["0193a5b4-7c1e-7b3a-9f2e-1d2c3b4a5f60"]
    created_at: "2026-12-13T10:00:00Z"
    last_sent_at: null
    last_error: null
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client import (
    ForgeshelfClientError,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.common import (
    AUTH_ARGUMENT_SPEC,
    client_from_module,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.notification import (
    KINDS,
    MAX_RECIPIENTS,
    SECRET_FIELDS,
    create_channel,
    current_request,
    delete_channel,
    find_channels,
    has_secret,
    http_url,
    invalid_addresses,
    list_channels,
    recipients,
    to_result,
    update_channel,
    valid_name,
    valid_topic,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.source import (
    find_forge,
    find_source,
    list_forges,
    list_sources,
)

TARGET_FIELDS = {"webhook": ("webhook_url", "secret"), "ntfy": ("server", "topic", "token"), "email": ("to",)}
REQUIRED_FIELDS = {"webhook": ("url",), "ntfy": ("server", "topic"), "email": ("to",)}
OPTION_NAMES = {"url": "webhook_url"}
SECRET_VIEW = {"webhook": "hasSecret", "ntfy": "hasToken"}


def argument_spec():
    spec = dict(AUTH_ARGUMENT_SPEC)
    spec.update(
        name=dict(type="str"),
        id=dict(type="str"),
        state=dict(type="str", choices=["present", "absent"], default="present"),
        kind=dict(type="str", choices=KINDS),
        webhook_url=dict(type="str"),
        secret=dict(type="str", no_log=True),
        server=dict(type="str"),
        topic=dict(type="str"),
        token=dict(type="str", no_log=True),
        to=dict(type="list", elements="str"),
        enabled=dict(type="bool"),
        include_prereleases=dict(type="bool"),
        sources=dict(
            type="list",
            elements="dict",
            options=dict(
                forge=dict(type="str"),
                owner=dict(type="str", required=True),
                repo=dict(type="str", required=True),
            ),
        ),
        update_secrets=dict(type="str", choices=["always", "on_create"], default="on_create", no_log=False),
    )
    return spec


def check_options(module):
    params = module.params
    if params["id"] is not None and not params["id"].strip():
        module.fail_json(msg="id must not be empty")
    if params["id"] is None and params["name"] is None:
        module.fail_json(msg="name is required unless id is given")
    if params["name"] is not None and not valid_name(params["name"]):
        module.fail_json(msg="name must be 1 to 100 characters")
    if params["webhook_url"] is not None and http_url(params["webhook_url"]) is None:
        module.fail_json(msg="webhook_url must be an http(s) address")
    if params["server"] is not None and http_url(params["server"]) is None:
        module.fail_json(msg="server must be an http(s) address")
    if params["topic"] is not None and not valid_topic(params["topic"]):
        module.fail_json(msg="topic must be 1 to 64 letters, digits, dashes or underscores")
    if params["to"] is not None and not 1 <= len(recipients(params["to"])) <= MAX_RECIPIENTS:
        module.fail_json(msg=f"give 1 to {MAX_RECIPIENTS} email addresses")
    if params["to"] is not None and invalid_addresses(recipients(params["to"])):
        module.fail_json(msg=f"invalid email addresses: {', '.join(invalid_addresses(recipients(params['to'])))}")
    if params["id"] is not None:
        params["id"] = params["id"].strip().lower()


def find_channel(module, channels):
    params = module.params
    if params["id"] is not None:
        return next((c for c in channels if str(c.get("id", "")).lower() == params["id"]), None)
    matches = find_channels(channels, params["name"])
    if len(matches) > 1:
        module.fail_json(msg=f"Several channels are named {params['name'].strip()!r}: select one with id")
    return matches[0] if matches else None


def source_ids(module, client, wanted):
    forges = list_forges(client)
    sources = list_sources(client)
    ids, missing = [], []
    for item in wanted:
        forge = find_forge(forges, item["forge"])
        source = find_source(sources, forge["id"], item["owner"], item["repo"]) if forge else None
        if source is None:
            missing.append(f"{item['forge'] or 'default forge'}:{item['owner']}/{item['repo']}")
        else:
            ids.append(source["id"])
    if missing and not module.check_mode:
        module.fail_json(msg=f"Unknown sources: {', '.join(missing)}")
    if missing:
        module.warn(f"Unknown sources, expected to be created by an earlier task: {', '.join(missing)}")
    return sorted(set(ids)), bool(missing)


def desired_target(module, current):
    """The target, without its secret."""
    params = module.params
    kind = params["kind"] or (current or {}).get("kind")
    if kind is None:
        module.fail_json(msg="kind is required to create a channel")
    misplaced = [f for k, fields in TARGET_FIELDS.items() if k != kind for f in fields if params[f] is not None]
    if misplaced:
        module.fail_json(msg=f"{', '.join(sorted(set(misplaced)))} do not apply to a {kind} channel")
    target = dict(current) if current and current.get("kind") == kind else {"kind": kind}
    if params["webhook_url"] is not None:
        target["url"] = http_url(params["webhook_url"])
    if params["server"] is not None:
        target["server"] = http_url(params["server"]).rstrip("/")
    if params["topic"] is not None:
        target["topic"] = params["topic"].strip()
    if params["to"] is not None:
        target["to"] = recipients(params["to"])
    missing = [OPTION_NAMES.get(f, f) for f in REQUIRED_FIELDS[kind] if target.get(f) is None]
    if missing:
        module.fail_json(msg=f"{', '.join(missing)} required for a {kind} channel")
    return target


def secret_change(module, kind, channel, kind_changed):
    """The secret to send, or None to keep the stored one."""
    field = SECRET_FIELDS.get(kind)
    value = module.params[field] if field else None
    if value is None:
        return None
    if not value.strip():
        return "" if channel is not None and not kind_changed and has_secret(channel) else None
    if channel is None or kind_changed or not has_secret(channel) or module.params["update_secrets"] == "always":
        return value.strip()
    return None


def simulated(channel, body, secret):
    kind = body["target"]["kind"]
    target = dict(body["target"])
    if kind in SECRET_VIEW:
        kept = channel is not None and channel["target"].get("kind") == kind and has_secret(channel)
        target[SECRET_VIEW[kind]] = bool(secret) if secret is not None else kept
    after = dict(channel or {}, **{k: v for k, v in body.items() if k != "target"})
    after["target"] = target
    return after


def run(module, client):
    params = module.params
    check_options(module)
    channel = find_channel(module, list_channels(client).get("channels") or [])

    if params["state"] == "absent":
        if channel is None:
            return dict(changed=False, notification={})
        if not module.check_mode:
            delete_channel(client, channel["id"])
        return dict(changed=True, notification={}, diff=dict(before=to_result(channel), after={}))

    if channel is None and params["id"] is not None:
        module.fail_json(msg=f"No channel has the id {params['id']}: give a name to create one")
    current = current_request(channel) if channel else None
    body = dict(current) if current else {"name": None, "enabled": True, "includePrereleases": False, "sourceIds": []}
    if params["name"] is not None:
        body["name"] = params["name"].strip()
    body["target"] = desired_target(module, current["target"] if current else None)
    if params["enabled"] is not None:
        body["enabled"] = params["enabled"]
    if params["include_prereleases"] is not None:
        body["includePrereleases"] = params["include_prereleases"]
    pending = False
    if params["sources"] is not None:
        body["sourceIds"], pending = source_ids(module, client, params["sources"])

    kind = body["target"]["kind"]
    kind_changed = current is not None and current["target"]["kind"] != kind
    secret = secret_change(module, kind, channel, kind_changed)
    changed = body != current or secret is not None or pending
    if not changed:
        return dict(changed=False, notification=to_result(channel))

    if params["sources"] is None and body["sourceIds"]:
        # The server keeps the ids of deleted sources, then rejects them.
        known = {s["id"] for s in list_sources(client)}
        body["sourceIds"] = [i for i in body["sourceIds"] if i in known]
        if not body["sourceIds"]:
            module.fail_json(
                msg=f"Every source the channel {body['name']!r} announced has been deleted, and an empty list announces "
                "every source: give sources, or [] to announce them all"
            )
    request = dict(body, target=dict(body["target"]))
    if secret is not None:
        request["target"][SECRET_FIELDS[kind]] = secret
    if module.check_mode:
        after = simulated(channel, body, secret)
    elif channel is None:
        after = create_channel(client, request)
    else:
        after = update_channel(client, channel["id"], request)
    before = to_result(channel) if channel else {}
    return dict(changed=True, notification=to_result(after), diff=dict(before=before, after=to_result(after)))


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
