from unittest.mock import MagicMock

import pytest

from ansible_collections.forgeshelf.forgeshelf.plugins.modules import forgeshelf_user, forgeshelf_user_info

from .test_forgeshelf_shelf import _shelf
from .test_forgeshelf_source import CODEBERG, GITHUB, SOURCE


def _user(**fields):
    user = {
        "id": "u-1",
        "username": "alice",
        "displayName": "Alice",
        "role": "user",
        "disabledAt": None,
        "createdAt": "t",
        "grants": [{"object": "instance", "level": "read", "origin": "local"}],
        "provider": None,
        "hasPassword": True,
        "rolePinned": False,
        "externalSubject": None,
    }
    user.update(fields)
    return user


SHELF_GRANT = {"object": "shelf", "id": "sh-1", "level": "admin", "origin": "local"}
OIDC_GRANT = {"object": "source", "id": "s-1", "level": "maintain", "origin": "oidc"}


class FakeClient:
    def __init__(self, users=None):
        self.users = [dict(u) for u in (users or [])]
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if (method, path) == ("GET", "/users"):
            return self.users
        if (method, path) == ("GET", "/shelves"):
            return [_shelf()]
        if (method, path) == ("GET", "/forges"):
            return [GITHUB, CODEBERG]
        if (method, path) == ("GET", "/sources"):
            return [SOURCE]
        if (method, path) == ("POST", "/users"):
            return _user(id="u-new", username=body["username"], displayName=body["displayName"], role=body["role"], grants=[])
        if method == "PUT" and path.endswith("/grants"):
            return _user(grants=[dict(g, origin="local") for g in body])
        if method == "PUT":
            return _user(displayName=body["displayName"], role=body["role"], disabledAt="t" if body["disabled"] else None)
        return None

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


def _module(check_mode=False, **params):
    defaults = dict(
        username="alice", api_username=None, api_token=None, display_name=None, password=None, update_password="on_create",
        role=None, role_pinned=None, disabled=None, grants=None,
    )
    defaults.update(params)
    module = MagicMock()
    module.params = defaults
    module.check_mode = check_mode
    module.fail_json.side_effect = SystemExit
    return module


def _grant(obj, level, **fields):
    grant = dict(object=obj, level=level, format=None, slug=None, forge=None, owner=None, repo=None)
    grant.update(fields)
    return grant


def _fail(module, client):
    with pytest.raises(SystemExit):
        forgeshelf_user.run(module, client)
    return module.fail_json.call_args.kwargs["msg"]


class TestCreate:
    def test_creates_an_account_with_grants(self):
        client = FakeClient()
        module = _module(password="long-password", display_name=" Alice ", grants=[
            _grant("shelf", "admin", format="apt", slug="internal"),
            _grant("instance", "read"),
            _grant("source", "maintain", owner="CLI", repo="cli.git"),
        ])
        result = forgeshelf_user.run(module, client)
        assert result["changed"] is True
        assert client.writes() == [
            ("POST", "/users", {"username": "alice", "displayName": "Alice", "password": "long-password", "role": "user"}),
            ("PUT", "/users/u-new/grants", [
                {"object": "instance", "level": "read"},
                {"object": "shelf", "level": "admin", "id": "sh-1"},
                {"object": "source", "level": "maintain", "id": "s-1"},
            ]),
        ]

    def test_disabled_at_creation(self):
        client = FakeClient()
        forgeshelf_user.run(_module(password="long-password", disabled=True), client)
        assert [c[1] for c in client.writes()] == ["/users", "/users/u-new"]

    def test_password_is_required(self):
        assert "password is required" in _fail(_module(), FakeClient())

    def test_check_mode_creates_nothing(self):
        client = FakeClient()
        result = forgeshelf_user.run(_module(check_mode=True, password="long-password", role="admin"), client)
        assert result["changed"] is True
        assert result["user"]["role"] == "admin"
        assert "password" not in result["user"]
        assert client.writes() == []

    @pytest.mark.parametrize(
        "params, message",
        [
            ({"username": "a b"}, "username"),
            ({"username": "x" * 65}, "username"),
            ({"display_name": " "}, "display_name"),
            ({"password": "short"}, "password must be"),
            ({"grants": [_grant("instance", "read", slug="x")]}, "slug do not apply"),
            ({"grants": [_grant("shelf", "read", format="apt")]}, "format and slug"),
            ({"grants": [_grant("source", "read", owner="cli")]}, "owner and repo"),
        ],
    )
    def test_invalid_options_fail_before_any_request(self, params, message):
        client = FakeClient()
        assert message in _fail(_module(**params), client)
        assert client.calls == []


class TestUpdate:
    def test_same_settings_are_idempotent(self):
        client = FakeClient([_user(grants=[SHELF_GRANT, {"object": "instance", "level": "read", "origin": "local"}, OIDC_GRANT])])
        module = _module(display_name="Alice ", role="user", disabled=False, password="long-password", grants=[
            _grant("instance", "read"),
            _grant("shelf", "maintain", format="apt", slug="internal"),
            _grant("shelf", "admin", format="apt", slug="internal"),
        ])
        assert forgeshelf_user.run(module, client)["changed"] is False
        assert client.writes() == []

    def test_updates_only_the_given_options(self):
        client = FakeClient([_user()])
        forgeshelf_user.run(_module(role="admin"), client)
        assert client.writes() == [("PUT", "/users/u-1", {"displayName": "Alice", "role": "admin", "disabled": False})]

    def test_password_is_sent_again_with_always(self):
        client = FakeClient([_user()])
        assert forgeshelf_user.run(_module(password="new-password", update_password="always"), client)["changed"] is True
        assert client.writes()[0][2]["password"] == "new-password"

    def test_role_pinned(self):
        client = FakeClient([_user()])
        forgeshelf_user.run(_module(role_pinned=True), client)
        assert client.writes()[0][2]["rolePinned"] is True

    def test_grants_replace_only_the_local_ones(self):
        client = FakeClient([_user(grants=[OIDC_GRANT])])
        result = forgeshelf_user.run(_module(grants=[]), client)
        assert result["changed"] is False
        forgeshelf_user.run(_module(grants=[_grant("instance", "maintain")]), client)
        assert client.writes() == [("PUT", "/users/u-1/grants", [{"object": "instance", "level": "maintain"}])]

    def test_unknown_shelf_or_source_fails(self):
        module = _module(grants=[_grant("shelf", "read", format="rpm", slug="nope"), _grant("source", "read", owner="x", repo="y")])
        message = _fail(module, FakeClient([_user()]))
        assert "shelf rpm/nope" in message
        assert "x/y" in message

    def test_check_mode_counts_targets_not_created_yet(self):
        client = FakeClient([_user()])
        module = _module(check_mode=True, grants=[_grant("instance", "read"), _grant("shelf", "read", format="rpm", slug="nope")])
        assert forgeshelf_user.run(module, client)["changed"] is True
        assert module.warn.called
        assert client.writes() == []

    def test_check_mode_shows_the_new_grants(self):
        client = FakeClient([_user(grants=[OIDC_GRANT])])
        result = forgeshelf_user.run(_module(check_mode=True, disabled=True, grants=[_grant("instance", "admin")]), client)
        assert result["user"]["disabled_at"] is not None
        assert result["user"]["grants"] == [
            {"object": "instance", "level": "admin", "origin": "local"},
            {"object": "source", "id": "s-1", "level": "maintain", "origin": "oidc"},
        ]
        assert client.writes() == []


class TestSignedInAccount:
    @pytest.mark.parametrize("users, params", [
        ([], {"password": "long-password"}),
        ([_user()], {"password": "long-password", "update_password": "always"}),
    ])
    def test_api_token_cannot_set_passwords(self, users, params):
        client = FakeClient(users)
        assert "API token cannot" in _fail(_module(api_token="fsa_x", **params), client)
        assert client.writes() == []

    def test_session_token_can_create_accounts(self):
        client = FakeClient()
        assert forgeshelf_user.run(_module(api_token="eyJ.jwt.sig", password="long-password"), client)["changed"] is True

    def test_own_user_role_account_with_instance_admin(self):
        client = FakeClient([_user()])
        assert forgeshelf_user.run(_module(api_username="alice"), client)["changed"] is False
        forgeshelf_user.run(_module(api_username="alice", grants=[_grant("instance", "admin")]), client)
        assert [c[1] for c in client.writes()] == ["/users/u-1/grants"]
        assert "stays an active admin" in _fail(_module(api_username="alice", display_name="A"), FakeClient([_user()]))

    def test_api_token_keeps_a_password_set_on_create(self):
        client = FakeClient([_user()])
        assert forgeshelf_user.run(_module(api_token="fsa_x", password="long-password"), client)["changed"] is False

    @pytest.mark.parametrize("params", [{"role": "user"}, {"disabled": True}])
    def test_own_account_stays_an_active_admin(self, params):
        client = FakeClient([_user(role="admin")])
        assert "stays an active admin" in _fail(_module(api_username="alice", **params), client)
        assert client.writes() == []
        assert forgeshelf_user.run(_module(api_username="bob", **params), client)["changed"] is True
        assert "stays an active admin" in _fail(_module(check_mode=True, api_username="alice", **params), client)


class TestInfo:
    def test_lists_and_filters(self):
        module = MagicMock()
        module.params = {"username": None}
        client = FakeClient([_user(), _user(id="u-2", username="bob")])
        assert len(forgeshelf_user_info.run(module, client)["users"]) == 2
        module.params = {"username": " bob "}
        result = forgeshelf_user_info.run(module, client)
        assert [u["id"] for u in result["users"]] == ["u-2"]
        assert result["users"][0]["display_name"] == "Alice"
