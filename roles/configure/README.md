# forgeshelf.forgeshelf.configure

Configure a Forgeshelf server through its API: the sources and their selection rules

## Table of contents

- [Requirements](#requirements)
- [Default Variables](#default-variables)
  - [forgeshelf_api_password](#forgeshelf_api_password)
  - [forgeshelf_api_token](#forgeshelf_api_token)
  - [forgeshelf_api_url](#forgeshelf_api_url)
  - [forgeshelf_api_username](#forgeshelf_api_username)
  - [forgeshelf_api_validate_certs](#forgeshelf_api_validate_certs)
  - [forgeshelf_environments](#forgeshelf_environments)
  - [forgeshelf_environments_prune](#forgeshelf_environments_prune)
  - [forgeshelf_group_rules](#forgeshelf_group_rules)
  - [forgeshelf_group_rules_prune](#forgeshelf_group_rules_prune)
  - [forgeshelf_notifications](#forgeshelf_notifications)
  - [forgeshelf_notifications_prune](#forgeshelf_notifications_prune)
  - [forgeshelf_shelves](#forgeshelf_shelves)
  - [forgeshelf_shelves_prune](#forgeshelf_shelves_prune)
  - [forgeshelf_sources](#forgeshelf_sources)
  - [forgeshelf_sources_prune](#forgeshelf_sources_prune)
  - [forgeshelf_users](#forgeshelf_users)
- [Dependencies](#dependencies)
- [License](#license)
- [Author](#author)

---

## Requirements

- Minimum Ansible version: `2.19`

## Default Variables

### forgeshelf_api_password

Password of forgeshelf_api_username. Required unless forgeshelf_api_token
is set.

**_Type:_** string<br />

#### Default value

```YAML
forgeshelf_api_password: ''
```

### forgeshelf_api_token

API token (fsa_..., Forgeshelf 0.3.0 and later) used instead of
forgeshelf_api_username and forgeshelf_api_password. It needs the scope of
what the role changes, and cannot create users or set their passwords.

**_Type:_** string<br />

#### Default value

```YAML
forgeshelf_api_token: ''
```

### forgeshelf_api_url

Address of the Forgeshelf server, reached from the host the role runs on.
The default is the server installed by forgeshelf.forgeshelf.install on the
same host.

**_Type:_** string<br />

#### Default value

```YAML
forgeshelf_api_url: http://127.0.0.1:8080
```

### forgeshelf_api_username

Account the role signs in with, with forgeshelf_api_password.

**_Type:_** string<br />

#### Default value

```YAML
forgeshelf_api_username: admin
```

### forgeshelf_api_validate_certs

Check the TLS certificate of the server.

**_Type:_** bool<br />

#### Default value

```YAML
forgeshelf_api_validate_certs: true
```

### forgeshelf_environments

Environments to manage, applied after the shelves. Each entry takes the
options of the forgeshelf.forgeshelf.forgeshelf_environment module: format
and slug of the shelf, name, and optionally channel, state and promote.

**_Type:_** list of dict<br />

#### Default value

```YAML
forgeshelf_environments: []
```

#### Example usage

```YAML
forgeshelf_environments:
  - format: "apt"
    slug: "internal"
    name: "prod"
  - format: "apt"
    slug: "internal"
    name: "staging"
    promote: true
```

### forgeshelf_environments_prune

Remove the environments, of every shelf, that forgeshelf_environments does
not list. Their clients then get 404.

**_Type:_** bool<br />

#### Default value

```YAML
forgeshelf_environments_prune: false
```

### forgeshelf_group_rules

Group rules to manage, applied last. Each entry takes the options of the
forgeshelf.forgeshelf.forgeshelf_group_rule module: provider, group, and
either role (admin) or object and level, with format and slug for a shelf,
or forge, owner and repo for a source; optionally state.

**_Type:_** list of dict<br />

#### Default value

```YAML
forgeshelf_group_rules: []
```

#### Example usage

```YAML
forgeshelf_group_rules:
  - provider: "oidc"
    group: "ops"
    role: "admin"
  - provider: "oidc"
    group: "dev"
    object: "shelf"
    format: "apt"
    slug: "internal"
    level: "maintain"
```

### forgeshelf_group_rules_prune

Remove the group rules that forgeshelf_group_rules does not list.

**_Type:_** bool<br />

#### Default value

```YAML
forgeshelf_group_rules_prune: false
```

### forgeshelf_notifications

Notification channels to manage, applied after the shelves, found by name.
Each entry takes the options of the forgeshelf.forgeshelf.forgeshelf_notification
module: name, and optionally state, kind (required for a new channel),
webhook_url, secret, server, topic, token, to, enabled, include_prereleases,
sources (forge, owner and repo of existing sources; empty for every source)
and update_secrets. The task of an entry with a secret or a token hides its
output. Two channels of the same name on the server make the role fail: remove
one first.

**_Type:_** list of dict<br />

#### Default value

```YAML
forgeshelf_notifications: []
```

#### Example usage

```YAML
forgeshelf_notifications:
  - name: "Releases"
    kind: "ntfy"
    server: "https://ntfy.sh"
    topic: "example-releases"
    token: "{{ vault_ntfy_token }}"
  - name: "Team"
    kind: "email"
    to: ["ops@example.org"]
```

### forgeshelf_notifications_prune

Remove the notification channels whose name forgeshelf_notifications does
not list.

**_Type:_** bool<br />

#### Default value

```YAML
forgeshelf_notifications_prune: false
```

### forgeshelf_shelves

Shelves to manage, applied after the sources. Each entry takes the options
of the forgeshelf.forgeshelf.forgeshelf_shelf module: format and slug, and
optionally state, name, visibility (required for a new shelf),
auto_include, sources (forge, owner and repo of existing sources) and
signing_key.

**_Type:_** list of dict<br />

#### Default value

```YAML
forgeshelf_shelves: []
```

#### Example usage

```YAML
forgeshelf_shelves:
  - format: "apt"
    slug: "default"
    visibility: "private"
  - format: "apt"
    slug: "internal"
    name: "Internal tools"
    visibility: "private"
    sources:
      - owner: "cli"
        repo: "cli"
```

### forgeshelf_shelves_prune

Remove the shelves of the server that forgeshelf_shelves does not list,
with their snapshots, environments and grants. The default shelves and the
shelves kept for a single source are never removed.

**_Type:_** bool<br />

#### Default value

```YAML
forgeshelf_shelves_prune: false
```

### forgeshelf_sources

Sources to manage. Each entry takes the options of the
forgeshelf.forgeshelf.forgeshelf_source module: owner and repo, and
optionally forge, state, enabled, formats (required for a new source),
architectures, include_pattern, exclude_pattern, keep_releases,
include_prereleases and poll_interval.

**_Type:_** list of dict<br />

#### Default value

```YAML
forgeshelf_sources: []
```

#### Example usage

```YAML
forgeshelf_sources:
  - owner: "cli"
    repo: "cli"
    formats: ["deb", "rpm"]
    keep_releases: 5
  - forge: "codeberg"
    owner: "forgejo"
    repo: "forgejo"
    formats: ["deb"]
```

### forgeshelf_sources_prune

Remove the sources of the server that forgeshelf_sources does not list,
with their releases, including those of a forge no longer configured. With
an empty forgeshelf_sources, every source is removed.

**_Type:_** bool<br />

#### Default value

```YAML
forgeshelf_sources_prune: false
```

### forgeshelf_users

Accounts to manage, applied last so that their grants can name the shelves
and sources above. Each entry takes the options of the
forgeshelf.forgeshelf.forgeshelf_user module: username, and optionally
display_name, password (required for a new account), update_password, role,
role_pinned, disabled and grants. Accounts cannot be deleted: disable them.
The task of an entry with a password hides its output. Creating accounts and
setting passwords need forgeshelf_api_password, not an API token.

**_Type:_** list of dict<br />

#### Default value

```YAML
forgeshelf_users: []
```

#### Example usage

```YAML
forgeshelf_users:
  - username: "alice"
    password: "{{ vault_alice_password }}"
    grants:
      - object: "instance"
        level: "read"
      - object: "shelf"
        format: "apt"
        slug: "internal"
        level: "admin"
  - username: "bob"
    disabled: true
```

## Dependencies

None.

## License

MPL-2.0

## Author

Clément Hubert
