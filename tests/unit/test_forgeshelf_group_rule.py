from unittest.mock import MagicMock

import pytest

from ansible_collections.forgeshelf.forgeshelf.plugins.modules import forgeshelf_group_rule, forgeshelf_group_rule_info

from .test_forgeshelf_shelf import _shelf
from .test_forgeshelf_source import CODEBERG, GITHUB, SOURCE

ADMIN_RULE = {"id": "r-1", "provider": "oidc", "group": "ops", "role": "admin", "createdAt": "t"}
INSTANCE_RULE = {"id": "r-2", "provider": "oidc", "group": "dev", "object": "instance", "level": "read", "createdAt": "t"}
SHELF_RULE = {"id": "r-3", "provider": "github", "group": "org/dev", "object": "shelf", "objectId": "sh-1",
              "level": "maintain", "createdAt": "t"}


class FakeClient:
    def __init__(self, rules=None):
        self.rules = [dict(r) for r in (rules or [])]
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if (method, path) == ("GET", "/group-rules"):
            return self.rules
        if (method, path) == ("GET", "/shelves"):
            return [_shelf()]
        if (method, path) == ("GET", "/forges"):
            return [GITHUB, CODEBERG]
        if (method, path) == ("GET", "/sources"):
            return [SOURCE]
        if method == "POST":
            created = {k: v for k, v in body.items() if k != "id"}
            if "id" in body:
                created["objectId"] = body["id"]
            return dict(created, id="r-new", createdAt="t")
        return None

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


def _module(check_mode=False, **params):
    defaults = dict(provider="oidc", group="ops", id=None, state="present", role=None, object=None, level=None,
                    format=None, slug=None, forge=None, owner=None, repo=None)
    defaults.update(params)
    module = MagicMock()
    module.params = defaults
    module.check_mode = check_mode
    module.fail_json.side_effect = SystemExit
    return module


def _fail(module, client):
    with pytest.raises(SystemExit):
        forgeshelf_group_rule.run(module, client)
    return module.fail_json.call_args.kwargs["msg"]


class TestRule:
    def test_adds_an_admin_rule(self):
        client = FakeClient()
        assert forgeshelf_group_rule.run(_module(group=" ops ", role="admin"), client)["changed"] is True
        assert client.writes() == [("POST", "/group-rules", {"provider": "oidc", "group": "ops", "role": "admin"})]

    def test_adds_grant_rules(self):
        client = FakeClient()
        forgeshelf_group_rule.run(_module(group="dev", object="instance", level="read"), client)
        forgeshelf_group_rule.run(_module(provider="github", group="org/dev", object="source", owner="cli", repo="cli", level="read"), client)
        assert [c[2] for c in client.writes()] == [
            {"provider": "oidc", "group": "dev", "object": "instance", "level": "read"},
            {"provider": "github", "group": "org/dev", "object": "source", "level": "read", "id": "s-1"},
        ]

    @pytest.mark.parametrize("params", [
        {"group": "ops", "role": "admin"},
        {"group": "dev", "object": "instance", "level": "read"},
        {"provider": "github", "group": "org/dev", "object": "shelf", "format": "apt", "slug": "internal", "level": "maintain"},
    ])
    def test_existing_rules_are_idempotent(self, params):
        client = FakeClient([ADMIN_RULE, INSTANCE_RULE, SHELF_RULE])
        assert forgeshelf_group_rule.run(_module(**params), client)["changed"] is False
        assert client.writes() == []

    def test_another_level_is_another_rule(self):
        client = FakeClient([INSTANCE_RULE])
        assert forgeshelf_group_rule.run(_module(group="dev", object="instance", level="maintain"), client)["changed"] is True

    def test_removes_the_rule_and_its_duplicates(self):
        client = FakeClient([ADMIN_RULE, dict(ADMIN_RULE, id="r-9"), INSTANCE_RULE])
        assert forgeshelf_group_rule.run(_module(role="admin", state="absent"), client)["changed"] is True
        assert client.writes() == [("DELETE", "/group-rules/r-1", None), ("DELETE", "/group-rules/r-9", None)]

    def test_absent_rule_is_idempotent(self):
        assert forgeshelf_group_rule.run(_module(role="admin", state="absent"), FakeClient())["changed"] is False
        module = _module(object="shelf", format="rpm", slug="nope", level="read", state="absent")
        assert forgeshelf_group_rule.run(module, FakeClient())["changed"] is False

    def test_unknown_target(self):
        assert "Unknown shelf rpm/nope" in _fail(_module(object="shelf", format="rpm", slug="nope", level="read"), FakeClient())
        module = _module(check_mode=True, object="shelf", format="rpm", slug="nope", level="read")
        assert forgeshelf_group_rule.run(module, FakeClient())["changed"] is True
        assert module.warn.called

    def test_check_mode_writes_nothing(self):
        client = FakeClient([ADMIN_RULE])
        assert forgeshelf_group_rule.run(_module(check_mode=True, group="dev", object="instance", level="read"), client)["changed"] is True
        assert forgeshelf_group_rule.run(_module(check_mode=True, role="admin", state="absent"), client)["changed"] is True
        assert client.writes() == []

    @pytest.mark.parametrize("params, message", [
        ({}, "either role=admin or a grant"),
        ({"group": " ", "role": "admin"}, "group must be"),
        ({"object": "instance"}, "level is required"),
        ({"role": "admin", "level": "read"}, "go with object"),
        ({"object": "instance", "level": "read", "slug": "x"}, "slug do not apply"),
        ({"object": "source", "level": "read", "owner": "cli"}, "owner and repo"),
    ])
    def test_invalid_options_fail_before_any_request(self, params, message):
        client = FakeClient()
        assert message in _fail(_module(**params), client)
        assert client.calls == []


class TestById:
    def test_removes_by_id(self):
        client = FakeClient([ADMIN_RULE, SHELF_RULE])
        module = _module(provider=None, group=None, id=" R-3 ", state="absent")
        assert forgeshelf_group_rule.run(module, client)["changed"] is True
        assert client.writes() == [("DELETE", "/group-rules/r-3", None)]
        assert forgeshelf_group_rule.run(_module(provider=None, group=None, id="r-9", state="absent"), client)["changed"] is False

    @pytest.mark.parametrize("params, message", [
        ({"id": "r-1"}, "state=absent"),
        ({"id": " ", "state": "absent"}, "must not be empty"),
        ({"group": None, "role": "admin"}, "provider and group are required"),
    ])
    def test_id_options(self, params, message):
        assert message in _fail(_module(**params), FakeClient([ADMIN_RULE]))


class TestInfo:
    def test_lists_and_filters(self):
        module = MagicMock()
        module.params = {"provider": None, "group": None}
        client = FakeClient([ADMIN_RULE, INSTANCE_RULE, SHELF_RULE])
        assert len(forgeshelf_group_rule_info.run(module, client)["rules"]) == 3
        module.params = {"provider": "github", "group": " org/dev "}
        result = forgeshelf_group_rule_info.run(module, client)
        assert [r["id"] for r in result["rules"]] == ["r-3"]
        assert result["rules"][0]["object_id"] == "sh-1"
