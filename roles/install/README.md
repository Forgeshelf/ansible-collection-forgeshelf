# forgeshelf.forgeshelf.install

Install Forgeshelf from its .deb or .rpm package and configure it. On Debian and Ubuntu, python3-apt is installed first, also in check mode.

## Table of contents

- [Requirements](#requirements)
- [Default Variables](#default-variables)
  - [forgeshelf_config](#forgeshelf_config)
  - [forgeshelf_health_check](#forgeshelf_health_check)
  - [forgeshelf_health_url](#forgeshelf_health_url)
  - [forgeshelf_release_url](#forgeshelf_release_url)
  - [forgeshelf_service_enabled](#forgeshelf_service_enabled)
  - [forgeshelf_service_overrides](#forgeshelf_service_overrides)
  - [forgeshelf_service_state](#forgeshelf_service_state)
  - [forgeshelf_version](#forgeshelf_version)
- [Dependencies](#dependencies)
- [License](#license)
- [Author](#author)

---

## Requirements

- Minimum Ansible version: `2.19`

## Default Variables

### forgeshelf_config

Settings written to /etc/forgeshelf/forgeshelf.env, as NAME: value. Each
one sets its own line and leaves the others as they are, in particular the
JWT_SECRET and FORGESHELF_ADMIN_PASSWORD the package generates at
installation. Every setting is described in the Forgeshelf documentation
(docs/configuration.md). A null value removes the setting. Values may not
contain control characters such as newlines.
Secrets can be given as NAME_FILE, the path of a file holding the value:
NAME is then removed, the server refusing both.
On a first installation the service starts only once these settings are
written, so FORGESHELF_ADMIN_USERNAME and FORGESHELF_ADMIN_PASSWORD set
here create the first administrator. Otherwise the package generates the
password: read it from the file, then change it from the interface. If a
first run stops after installing the package and the host reboots before
the next run, the service starts with the generated password.

**_Type:_** dict<br />

#### Default value

```YAML
forgeshelf_config: {}
```

#### Example usage

```YAML
forgeshelf_config:
  FORGESHELF_PUBLIC_URL: "https://packages.example.org"
  FORGESHELF_GITHUB_TOKEN: "{{ vault_forgeshelf_github_token }}"
  DATABASE_URL: "postgres://forgeshelf:{{ vault_db_password }}@db.example.org/forgeshelf"
```

### forgeshelf_health_check

Wait until the server answers on forgeshelf_health_url once the service is
started.

**_Type:_** bool<br />

#### Default value

```YAML
forgeshelf_health_check: true
```

### forgeshelf_health_url

Health endpoint of the server, derived from BIND_ADDR in forgeshelf_config
(127.0.0.1:8080 by default).

**_Type:_** string<br />

#### Default value

```YAML
forgeshelf_health_url: >-
  http://{{ (forgeshelf_config['BIND_ADDR'] | default('127.0.0.1:8080', true))
  | ansible.builtin.regex_replace('^(0\.0\.0\.0|\[::\]):', '127.0.0.1:') }}/health
```

### forgeshelf_release_url

Base URL of the release assets. The role downloads the package and the
SHA256SUMS file from it, and checks the package against SHA256SUMS.

**_Type:_** string<br />

#### Default value

```YAML
forgeshelf_release_url: https://github.com/Forgeshelf/forgeshelf/releases/download/v{{ forgeshelf_version }}
```

### forgeshelf_service_enabled

Start the forgeshelf service at boot.

**_Type:_** bool<br />

#### Default value

```YAML
forgeshelf_service_enabled: true
```

### forgeshelf_service_overrides

[Service] settings of a systemd drop-in for the forgeshelf service, as
NAME: value. Use it to relax the sandbox in a container that may not
create namespaces (unprivileged LXC, rootless Podman), where the service
fails with status=217/USER. The drop-in is removed when empty.

**_Type:_** dict<br />

#### Default value

```YAML
forgeshelf_service_overrides: {}
```

#### Example usage

```YAML
forgeshelf_service_overrides:
  PrivateDevices: "no"
  ProtectKernelTunables: "no"
```

### forgeshelf_service_state

State of the forgeshelf service: started or stopped.

**_Type:_** string<br />

#### Default value

```YAML
forgeshelf_service_state: started
```

### forgeshelf_version

Forgeshelf version to install, from the .deb or .rpm package attached to the
GitHub release (packages exist from 0.2.1). Changing it upgrades the
package and keeps the configuration file; database migrations run when the
service restarts. A version older than the installed one is refused.

**_Type:_** string<br />

#### Default value

```YAML
forgeshelf_version: 0.11.0
```

## Dependencies

None.

## License

MPL-2.0

## Author

Clément Hubert
