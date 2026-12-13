"""Options and client shared by the modules."""

from __future__ import annotations

from .client import ForgeshelfClient

AUTH_ARGUMENT_SPEC = dict(
    url=dict(type="str", required=True),
    api_username=dict(type="str"),
    api_password=dict(type="str", no_log=True),
    api_token=dict(type="str", no_log=True),
    validate_certs=dict(type="bool", default=True),
    timeout=dict(type="int", default=30),
)


def client_from_module(module) -> ForgeshelfClient:
    params = module.params
    return ForgeshelfClient(
        url=params["url"],
        username=params["api_username"],
        password=params["api_password"],
        token=params["api_token"],
        timeout=params["timeout"],
        validate_certs=params["validate_certs"],
    )


def snake_case(data: dict) -> dict:
    """camelCase keys of an API object as snake_case."""
    out = {}
    for key, value in data.items():
        name = "".join("_" + c.lower() if c.isupper() else c for c in key)
        out[name] = value
    return out
