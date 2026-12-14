from unittest.mock import MagicMock

import pytest

from ansible_collections.forgeshelf.forgeshelf.plugins.modules import (
    forgeshelf_environment,
    forgeshelf_environment_info,
)

from .test_forgeshelf_shelf import _shelf

PUBLISHED = "2026-12-13T09:58:00Z"


def _env(**fields):
    env = {
        "id": "e-1",
        "shelfId": "sh-1",
        "name": "prod",
        "channel": "stable",
        "createdAt": "t",
        "versions": [{"id": "v-1", "source": "snapshot", "sourceId": "snap-1", "snapshotPublishedAt": PUBLISHED,
                      "packages": 2, "promotedAt": "t", "promotedBy": None}],
        "canRollBack": False,
    }
    env.update(fields)
    return env


def _published_shelf(published_at=PUBLISHED):
    return _shelf(channels={
        "stable": {"packages": 2, "pending": 0, "invalid": 0,
                   "published": {"publishedAt": published_at, "packages": 2} if published_at else None},
        "prerelease": {"packages": 0, "pending": 0, "invalid": 0, "published": None},
    })


class FakeClient:
    def __init__(self, environments=None, shelf=None):
        self.environments = [dict(e) for e in (environments or [])]
        self.shelf = shelf or _published_shelf()
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if (method, path) == ("GET", "/shelves"):
            return [self.shelf]
        if (method, path) == ("GET", "/shelves/sh-1/environments"):
            return self.environments
        if (method, path) == ("POST", "/shelves/sh-1/environments"):
            return _env(id="e-new", **body)
        if method == "POST" and path.endswith("/promote"):
            return _env(versions=[{"id": "v-2", "source": "snapshot", "snapshotPublishedAt": "new"}])
        return None

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


def _module(check_mode=False, **params):
    defaults = dict(format="apt", slug="internal", name="prod", channel=None, state="present", promote=False)
    defaults.update(params)
    module = MagicMock()
    module.params = defaults
    module.check_mode = check_mode
    module.fail_json.side_effect = SystemExit
    return module


def _fail(module, client):
    with pytest.raises(SystemExit):
        forgeshelf_environment.run(module, client)
    return module.fail_json.call_args.kwargs["msg"]


class TestEnvironment:
    def test_creates_an_environment(self):
        client = FakeClient()
        result = forgeshelf_environment.run(_module(name=" staging ", channel="prerelease"), client)
        assert result["changed"] is True
        assert client.writes() == [("POST", "/shelves/sh-1/environments", {"name": "staging", "channel": "prerelease"})]
        assert result["environment"]["format"] == "apt"

    def test_existing_environment_is_idempotent(self):
        client = FakeClient([_env()])
        assert forgeshelf_environment.run(_module(), client)["changed"] is False
        assert client.writes() == []

    def test_channel_cannot_change(self):
        assert "cannot change" in _fail(_module(channel="prerelease"), FakeClient([_env()]))
        staging = _env(channel="prerelease")
        assert forgeshelf_environment.run(_module(promote=True), FakeClient([staging]))["changed"] is False

    def test_new_environment_follows_stable_by_default(self):
        client = FakeClient()
        forgeshelf_environment.run(_module(), client)
        assert client.writes()[0][2]["channel"] == "stable"

    @pytest.mark.parametrize("name", ["Prod", "1prod", "stable", "repo", "x" * 33])
    def test_invalid_names_fail_before_any_request(self, name):
        client = FakeClient()
        assert "name must be" in _fail(_module(name=name), client)
        assert client.calls == []

    def test_unknown_shelf(self):
        assert "Unknown shelf apt/nope" in _fail(_module(slug="nope"), FakeClient())
        assert forgeshelf_environment.run(_module(slug="nope", state="absent"), FakeClient())["changed"] is False
        module = _module(check_mode=True, slug="nope")
        assert forgeshelf_environment.run(module, FakeClient())["changed"] is True
        assert module.warn.called

    def test_removes_an_environment(self):
        client = FakeClient([_env()])
        assert forgeshelf_environment.run(_module(state="absent"), client)["changed"] is True
        assert client.writes() == [("DELETE", "/environments/e-1", None)]
        assert forgeshelf_environment.run(_module(state="absent"), FakeClient())["changed"] is False

    def test_check_mode_writes_nothing(self):
        for client, params in [(FakeClient(), {}), (FakeClient([_env()]), {"state": "absent"}),
                               (FakeClient([_env()], _published_shelf("newer")), {"promote": True})]:
            assert forgeshelf_environment.run(_module(check_mode=True, **params), client)["changed"] is True
            assert client.writes() == []


class TestPromote:
    def test_promotes_when_the_channel_published_a_newer_snapshot(self):
        client = FakeClient([_env()], _published_shelf("newer"))
        assert forgeshelf_environment.run(_module(promote=True), client)["changed"] is True
        assert client.writes() == [("POST", "/environments/e-1/promote", None)]

    def test_serving_the_latest_snapshot_is_idempotent(self):
        client = FakeClient([_env()])
        assert forgeshelf_environment.run(_module(promote=True), client)["changed"] is False
        assert client.writes() == []

    def test_rollback_to_an_older_snapshot_promotes_again(self):
        rolled_back = _env(versions=[
            {"id": "v-3", "source": "rollback", "sourceId": "v-1", "snapshotPublishedAt": None},
            {"id": "v-2", "source": "snapshot", "sourceId": "snap-2", "snapshotPublishedAt": PUBLISHED},
            {"id": "v-1", "source": "snapshot", "sourceId": "snap-1", "snapshotPublishedAt": "older"},
        ])
        assert forgeshelf_environment.run(_module(promote=True), FakeClient([rolled_back]))["changed"] is True

    def test_rollback_to_the_latest_snapshot_is_idempotent(self):
        rolled_back = _env(versions=[
            {"id": "v-3", "source": "rollback", "sourceId": "v-1", "snapshotPublishedAt": None},
            {"id": "v-2", "source": "snapshot", "sourceId": "snap-1", "snapshotPublishedAt": PUBLISHED},
            {"id": "v-1", "source": "snapshot", "sourceId": "snap-1", "snapshotPublishedAt": PUBLISHED},
        ])
        assert forgeshelf_environment.run(_module(promote=True), FakeClient([rolled_back]))["changed"] is False

    def test_rollback_beyond_the_listed_versions_promotes(self):
        rolled_back = _env(versions=[{"id": "v-9", "source": "rollback", "sourceId": "v-0", "snapshotPublishedAt": None}])
        assert forgeshelf_environment.run(_module(promote=True), FakeClient([rolled_back]))["changed"] is True

    def test_check_mode_diff_shows_the_promotion(self):
        client = FakeClient([_env()], _published_shelf("newer"))
        result = forgeshelf_environment.run(_module(check_mode=True, promote=True), client)
        assert result["diff"]["after"]["versions"][0]["snapshot_published_at"] == "newer"

    def test_unpublished_channel_only_warns(self):
        module = _module(promote=True)
        client = FakeClient([_env(versions=[])], _published_shelf(None))
        assert forgeshelf_environment.run(module, client)["changed"] is False
        assert module.warn.called
        assert client.writes() == []


class TestInfo:
    def test_lists_the_environments_of_the_shelves(self):
        module = MagicMock()
        module.params = {"format": None, "slug": None}
        client = FakeClient([_env(), _env(id="e-2", name="staging")])
        result = forgeshelf_environment_info.run(module, client)
        assert [(e["slug"], e["name"]) for e in result["environments"]] == [("internal", "prod"), ("internal", "staging")]
        module.params = {"format": "rpm", "slug": None}
        assert forgeshelf_environment_info.run(module, client)["environments"] == []
