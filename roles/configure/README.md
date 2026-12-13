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
  - [forgeshelf_sources](#forgeshelf_sources)
  - [forgeshelf_sources_prune](#forgeshelf_sources_prune)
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

Session token used instead of forgeshelf_api_username and
forgeshelf_api_password.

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

## Dependencies

None.

## License

MPL-2.0

## Author

Clément Hubert
