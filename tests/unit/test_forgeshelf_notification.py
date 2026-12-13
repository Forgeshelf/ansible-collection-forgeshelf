from unittest.mock import MagicMock

import pytest

from ansible_collections.forgeshelf.forgeshelf.plugins.modules import (
    forgeshelf_notification,
    forgeshelf_notification_info,
)

from .test_forgeshelf_source import CODEBERG, GITHUB, SOURCE


def _channel(**fields):
    channel = {
        "id": "n-1",
        "name": "Releases",
        "target": {"kind": "ntfy", "server": "https://ntfy.sh", "topic": "rel", "hasToken": True},
        "enabled": True,
        "includePrereleases": False,
        "sourceIds": [],
        "createdAt": "t",
        "lastSentAt": None,
        "lastError": None,
    }
    channel.update(fields)
    return channel


WEBHOOK = _channel(id="n-2", name="Hook", target={"kind": "webhook", "url": "https://h.example/x", "hasSecret": False})


class FakeClient:
    def __init__(self, channels=None):
        self.channels = [dict(c) for c in (channels or [])]
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if (method, path) == ("GET", "/forges"):
            return [GITHUB, CODEBERG]
        if (method, path) == ("GET", "/sources"):
            return [SOURCE]
        if (method, path) == ("GET", "/notifications"):
            return {"emailConfigured": False, "channels": self.channels}
        if method in ("POST", "PUT"):
            target = {k: v for k, v in body["target"].items() if k not in ("secret", "token")}
            channel = dict(body, id="n-new" if method == "POST" else path.rsplit("/", 1)[1], target=target)
            return channel
        return None

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


def _module(check_mode=False, **params):
    defaults = dict(
        name="Releases", id=None, state="present", kind=None, webhook_url=None, secret=None,
        server=None, topic=None, token=None, to=None, enabled=None, include_prereleases=None,
        sources=None, update_secrets="on_create",
    )
    defaults.update(params)
    module = MagicMock()
    module.params = defaults
    module.check_mode = check_mode
    module.fail_json.side_effect = SystemExit
    return module


def _fail(module, client):
    with pytest.raises(SystemExit):
        forgeshelf_notification.run(module, client)
    return module.fail_json.call_args.kwargs["msg"]


class TestCreate:
    def test_creates_an_ntfy_channel_with_its_token(self):
        client = FakeClient()
        module = _module(kind="ntfy", server="https://ntfy.sh/", topic=" rel ", token="tk",
                         sources=[{"forge": None, "owner": "cli", "repo": "cli"}])
        result = forgeshelf_notification.run(module, client)
        assert result["changed"] is True
        assert client.writes() == [(
            "POST", "/notifications",
            {"name": "Releases", "enabled": True, "includePrereleases": False, "sourceIds": ["s-1"],
             "target": {"kind": "ntfy", "server": "https://ntfy.sh", "topic": "rel", "token": "tk"}},
        )]

    def test_creates_an_email_channel(self):
        client = FakeClient()
        forgeshelf_notification.run(_module(kind="email", to=[" a@example.org ", ""]), client)
        assert client.writes()[0][2]["target"] == {"kind": "email", "to": ["a@example.org"]}

    @pytest.mark.parametrize(
        "params, message",
        [
            ({}, "kind is required"),
            ({"kind": "webhook"}, "webhook_url required"),
            ({"kind": "ntfy", "server": "https://ntfy.sh"}, "topic required"),
            ({"kind": "webhook", "webhook_url": "https://h", "topic": "x"}, "topic do not apply"),
            ({"kind": "email", "to": ["a@b.c"], "secret": "s"}, "secret do not apply"),
        ],
    )
    def test_incomplete_targets_fail(self, params, message):
        client = FakeClient()
        assert message in _fail(_module(**params), client)
        assert client.writes() == []

    @pytest.mark.parametrize(
        "params, message",
        [
            ({"name": " "}, "name"),
            ({"name": None}, "name is required"),
            ({"id": " "}, "id must not be empty"),
            ({"webhook_url": "ftp://x"}, "webhook_url"),
            ({"server": "ntfy.sh"}, "server"),
            ({"topic": "a b"}, "topic"),
            ({"to": []}, "email addresses"),
            ({"to": ["a@b.c"] * 21}, "email addresses"),
            ({"to": ["a@b.c", "not-an-address"]}, "invalid email addresses: not-an-address"),
        ],
    )
    def test_invalid_options_fail_before_any_request(self, params, message):
        client = FakeClient()
        assert message in _fail(_module(**params), client)
        assert client.calls == []

    def test_id_never_creates(self):
        assert "No channel has the id" in _fail(_module(id="n-9", kind="email", to=["a@b.c"]), FakeClient())

    def test_check_mode_creates_nothing(self):
        client = FakeClient()
        result = forgeshelf_notification.run(_module(check_mode=True, kind="webhook", webhook_url="https://h/x", secret="s"), client)
        assert result["changed"] is True
        assert result["notification"]["target"]["has_secret"] is True
        assert "secret" not in result["notification"]["target"]
        assert client.writes() == []


class TestUpdate:
    def test_same_settings_are_idempotent(self):
        client = FakeClient([_channel()])
        module = _module(kind="ntfy", server="https://ntfy.sh/", topic="rel", token="tk", enabled=True)
        assert forgeshelf_notification.run(module, client)["changed"] is False
        assert client.writes() == []

    def test_token_is_sent_again_with_always(self):
        client = FakeClient([_channel()])
        result = forgeshelf_notification.run(_module(token="tk2", update_secrets="always"), client)
        assert result["changed"] is True
        assert client.writes()[0][2]["target"]["token"] == "tk2"

    def test_missing_secret_is_added(self):
        client = FakeClient([WEBHOOK])
        assert forgeshelf_notification.run(_module(name="Hook", secret="s"), client)["changed"] is True
        assert client.writes()[0][2]["target"] == {"kind": "webhook", "url": "https://h.example/x", "secret": "s"}

    def test_empty_secret_removes_it(self):
        client = FakeClient([_channel()])
        assert forgeshelf_notification.run(_module(token=""), client)["changed"] is True
        assert client.writes()[0][2]["target"]["token"] == ""
        assert forgeshelf_notification.run(_module(name="Hook", secret=""), FakeClient([WEBHOOK]))["changed"] is False

    def test_kept_secret_is_not_sent(self):
        client = FakeClient([_channel()])
        forgeshelf_notification.run(_module(enabled=False), client)
        assert client.writes()[0][2]["target"] == {"kind": "ntfy", "server": "https://ntfy.sh", "topic": "rel"}
        assert client.writes()[0][2]["enabled"] is False

    def test_changing_kind_replaces_the_target(self):
        client = FakeClient([_channel()])
        forgeshelf_notification.run(_module(kind="email", to=["a@b.c"]), client)
        assert client.writes()[0][2]["target"] == {"kind": "email", "to": ["a@b.c"]}
        assert "webhook_url required" in _fail(_module(kind="webhook"), FakeClient([_channel()]))

    def test_rename_by_id(self):
        client = FakeClient([_channel(), _channel(id="n-3")])
        assert "Several channels" in _fail(_module(enabled=False), client)
        forgeshelf_notification.run(_module(id="n-3", name="Other"), client)
        assert client.writes()[0][1] == "/notifications/n-3"
        assert client.writes()[0][2]["name"] == "Other"

    def test_id_is_case_insensitive(self):
        client = FakeClient([_channel()])
        assert forgeshelf_notification.run(_module(state="absent", name=None, id=" N-1 "), client)["changed"] is True

    def test_ids_of_deleted_sources_are_dropped(self):
        client = FakeClient([_channel(sourceIds=["s-1", "s-gone"])])
        forgeshelf_notification.run(_module(enabled=False), client)
        assert client.writes()[0][2]["sourceIds"] == ["s-1"]
        assert forgeshelf_notification.run(_module(enabled=True), FakeClient([_channel(sourceIds=["s-gone"])]))["changed"] is False

    def test_channel_of_deleted_sources_is_not_widened(self):
        client = FakeClient([_channel(sourceIds=["s-gone"])])
        assert "has been deleted" in _fail(_module(enabled=False), client)
        assert client.writes() == []
        assert "has been deleted" in _fail(_module(check_mode=True, enabled=False), client)
        assert client.writes() == []
        client = FakeClient([_channel(sourceIds=["s-gone"])])
        forgeshelf_notification.run(_module(enabled=False, sources=[]), client)
        assert client.writes()[0][2]["sourceIds"] == []

    def test_source_order_does_not_matter(self):
        client = FakeClient([_channel(sourceIds=["s-1"])])
        module = _module(sources=[{"forge": "github", "owner": "CLI", "repo": "cli.git"}])
        assert forgeshelf_notification.run(module, client)["changed"] is False

    def test_check_mode_counts_sources_not_created_yet(self):
        client = FakeClient([_channel()])
        module = _module(check_mode=True, sources=[{"forge": None, "owner": "new", "repo": "repo"}])
        assert forgeshelf_notification.run(module, client)["changed"] is True
        assert module.warn.called
        assert client.writes() == []

    def test_unknown_sources_fail(self):
        assert "Unknown sources" in _fail(_module(sources=[{"forge": None, "owner": "x", "repo": "y"}]), FakeClient([_channel()]))


class TestRemove:
    def test_removes_by_name_or_id(self):
        client = FakeClient([_channel()])
        assert forgeshelf_notification.run(_module(state="absent"), client)["changed"] is True
        client = FakeClient([_channel()])
        assert forgeshelf_notification.run(_module(state="absent", name=None, id="n-1"), client)["changed"] is True
        assert client.writes() == [("DELETE", "/notifications/n-1", None)]

    def test_absent_is_idempotent(self):
        assert forgeshelf_notification.run(_module(state="absent"), FakeClient())["changed"] is False

    def test_check_mode_removes_nothing(self):
        client = FakeClient([_channel()])
        assert forgeshelf_notification.run(_module(check_mode=True, state="absent"), client)["changed"] is True
        assert client.writes() == []


class TestInfo:
    def test_lists_and_filters(self):
        module = MagicMock()
        module.params = {"name": None}
        client = FakeClient([_channel(), WEBHOOK])
        result = forgeshelf_notification_info.run(module, client)
        assert [c["name"] for c in result["notifications"]] == ["Releases", "Hook"]
        assert result["email_configured"] is False
        assert result["notifications"][0]["target"]["has_token"] is True
        module.params = {"name": " Hook "}
        assert [c["id"] for c in forgeshelf_notification_info.run(module, client)["notifications"]] == ["n-2"]
