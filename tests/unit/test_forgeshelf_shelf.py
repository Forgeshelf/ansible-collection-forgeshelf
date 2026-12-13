from unittest.mock import MagicMock

import pytest

from ansible_collections.forgeshelf.forgeshelf.plugins.modules import forgeshelf_shelf, forgeshelf_shelf_info

from .test_forgeshelf_source import CODEBERG, GITHUB, SOURCE

FORGEJO = dict(SOURCE, id="s-fj", forgeId="f-cb", owner="forgejo", repo="forgejo")
SOURCES = [SOURCE, FORGEJO]


def _shelf(**fields):
    shelf = {
        "id": "sh-1",
        "format": "apt",
        "packageFormat": "deb",
        "slug": "internal",
        "name": "Internal tools",
        "visibility": "private",
        "autoInclude": False,
        "sourceId": None,
        "ownKey": None,
        "sources": [{"id": "s-1", "forgeId": "f-gh", "owner": "cli", "repo": "cli", "enabled": True}],
        "channels": {
            "stable": {"packages": 2, "pending": 0, "invalid": 0, "published": {"publishedAt": "t", "packages": 2}},
            "prerelease": {"packages": 0, "pending": 0, "invalid": 0, "published": None},
        },
    }
    shelf.update(fields)
    return shelf


DEFAULT_APT = _shelf(id="sh-def", slug="default", name="APT", visibility="public", autoInclude=True, sources=[])


class FakeClient:
    def __init__(self, shelves=None, sources=None):
        self.shelves = [dict(s) for s in (shelves or [])]
        self.sources = sources if sources is not None else SOURCES
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if (method, path) == ("GET", "/forges"):
            return [GITHUB, CODEBERG]
        if (method, path) == ("GET", "/sources"):
            return self.sources
        if (method, path) == ("GET", "/shelves"):
            return self.shelves
        if (method, path) == ("POST", "/shelves"):
            return _shelf(id="sh-new", **{k: v for k, v in body.items() if k != "sourceIds"})
        if method == "PUT":
            return _shelf(**{k: v for k, v in body.items() if k != "sourceIds"})
        if method == "POST" and path.endswith("/signing-key"):
            return _shelf(ownKey={"fingerprint": "ABCD", "algorithm": "ed25519", "createdAt": "t"})
        if method == "DELETE" and path.endswith("/signing-key"):
            return _shelf(ownKey=None)
        return None

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


def _module(check_mode=False, **params):
    defaults = dict(
        format="apt", slug="internal", state="present", name=None, visibility=None,
        auto_include=None, sources=None, signing_key=None,
    )
    defaults.update(params)
    module = MagicMock()
    module.params = defaults
    module.check_mode = check_mode
    module.fail_json.side_effect = SystemExit
    return module


def _ref(owner, repo, forge=None):
    return {"forge": forge, "owner": owner, "repo": repo}


class TestCreate:
    def test_creates_a_shelf_of_chosen_sources(self):
        client = FakeClient()
        module = _module(visibility="private", sources=[_ref("forgejo", "forgejo", "Codeberg"), _ref("CLI", "cli.git")])
        result = forgeshelf_shelf.run(module, client)
        assert result["changed"] is True
        assert client.writes()[0] == (
            "POST",
            "/shelves",
            {"name": "internal", "visibility": "private", "autoInclude": False,
             "sourceIds": ["s-1", "s-fj"], "format": "apt", "slug": "internal"},
        )

    def test_visibility_is_required(self):
        module = _module(auto_include=True)
        with pytest.raises(SystemExit):
            forgeshelf_shelf.run(module, FakeClient())
        assert "visibility is required" in module.fail_json.call_args.kwargs["msg"]

    def test_sources_or_auto_include_are_required(self):
        module = _module(visibility="public")
        with pytest.raises(SystemExit):
            forgeshelf_shelf.run(module, FakeClient())
        assert "auto_include" in module.fail_json.call_args.kwargs["msg"]

    def test_unknown_sources_fail(self):
        module = _module(visibility="public", sources=[_ref("nobody", "nothing"), _ref("cli", "cli", "gitlab")])
        client = FakeClient()
        with pytest.raises(SystemExit):
            forgeshelf_shelf.run(module, client)
        assert "nobody/nothing" in module.fail_json.call_args.kwargs["msg"]
        assert "gitlab:cli/cli" in module.fail_json.call_args.kwargs["msg"]
        assert client.writes() == []

    def test_own_signing_key_at_creation(self):
        client = FakeClient()
        result = forgeshelf_shelf.run(_module(visibility="public", auto_include=True, signing_key="own"), client)
        assert [c[1] for c in client.writes()] == ["/shelves", "/shelves/sh-new/signing-key"]
        assert result["shelf"]["own_key"]["fingerprint"] == "ABCD"

    def test_check_mode_tolerates_sources_not_created_yet(self):
        module = _module(check_mode=True, visibility="public", sources=[_ref("nobody", "nothing")])
        client = FakeClient()
        assert forgeshelf_shelf.run(module, client)["changed"] is True
        assert "nobody/nothing" in module.warn.call_args.args[0]
        assert client.writes() == []

    def test_check_mode_shows_the_own_key(self):
        client = FakeClient()
        result = forgeshelf_shelf.run(_module(check_mode=True, visibility="public", auto_include=True, signing_key="own"), client)
        assert result["diff"]["after"]["own_key"] is not None
        assert "channels" not in result["diff"]["after"]
        assert client.writes() == []

    def test_slug_is_trimmed(self):
        client = FakeClient([_shelf()])
        assert forgeshelf_shelf.run(_module(slug=" internal ", visibility="private"), client)["changed"] is False

    def test_check_mode_creates_nothing(self):
        client = FakeClient()
        result = forgeshelf_shelf.run(_module(check_mode=True, visibility="public", sources=[_ref("cli", "cli")]), client)
        assert result["changed"] is True
        assert result["shelf"]["sources"][0]["repo"] == "cli"
        assert client.writes() == []

    @pytest.mark.parametrize(
        "params, message",
        [
            ({"slug": "Internal"}, "slug"),
            ({"slug": "1abc"}, "slug"),
            ({"slug": "a" * 33}, "slug"),
            ({"name": "   "}, "name"),
            ({"name": "x" * 101}, "name"),
            ({"auto_include": True, "sources": [{"forge": None, "owner": "cli", "repo": "cli"}]}, "not both"),
        ],
    )
    def test_invalid_options_fail_before_any_request(self, params, message):
        module = _module(visibility="public", **params)
        client = FakeClient()
        with pytest.raises(SystemExit):
            forgeshelf_shelf.run(module, client)
        assert message in module.fail_json.call_args.kwargs["msg"]
        assert client.calls == []


class TestUpdate:
    def test_unchanged_shelf_is_idempotent(self):
        client = FakeClient([_shelf()])
        result = forgeshelf_shelf.run(_module(name=" Internal tools ", visibility="private", sources=[_ref("cli", "cli")]), client)
        assert result["changed"] is False
        assert client.writes() == []

    def test_updates_only_the_given_options(self):
        client = FakeClient([_shelf()])
        result = forgeshelf_shelf.run(_module(visibility="public"), client)
        assert result["changed"] is True
        assert client.writes()[0] == (
            "PUT",
            "/shelves/sh-1",
            {"name": "Internal tools", "visibility": "public", "autoInclude": False, "sourceIds": ["s-1"]},
        )

    def test_switching_to_auto_include_drops_the_source_list(self):
        client = FakeClient([_shelf()])
        forgeshelf_shelf.run(_module(auto_include=True), client)
        assert client.writes()[0][2]["sourceIds"] == []
        assert client.writes()[0][2]["autoInclude"] is True

    def test_auto_include_reads_no_source_outside_check_mode(self):
        client = FakeClient([_shelf()])
        forgeshelf_shelf.run(_module(auto_include=True), client)
        assert ("GET", "/sources", None) not in client.calls

    def test_auto_include_shelf_ignores_its_listed_sources(self):
        client = FakeClient([DEFAULT_APT])
        result = forgeshelf_shelf.run(_module(slug="default", visibility="public"), client)
        assert result["changed"] is False

    def test_check_mode_updates_nothing(self):
        client = FakeClient([_shelf()])
        result = forgeshelf_shelf.run(_module(check_mode=True, sources=[_ref("forgejo", "forgejo", "codeberg")]), client)
        assert result["changed"] is True
        assert [s["id"] for s in result["shelf"]["sources"]] == ["s-fj"]
        assert result["diff"]["before"]["sources"][0]["id"] == "s-1"
        assert set(result["shelf"]["sources"][0]) == {"id", "forge_id", "forge", "owner", "repo", "enabled"}
        assert client.writes() == []

    def test_check_mode_counts_sources_not_created_yet(self):
        client = FakeClient([_shelf()])
        module = _module(check_mode=True, sources=[_ref("cli", "cli"), _ref("new", "repo")])
        assert forgeshelf_shelf.run(module, client)["changed"] is True
        assert client.writes() == []

    def test_check_mode_auto_include_lists_the_sources_of_the_format(self):
        rpm_only = dict(SOURCE, id="s-rpm", formats=["rpm"])
        client = FakeClient([_shelf()], sources=SOURCES + [rpm_only])
        result = forgeshelf_shelf.run(_module(check_mode=True, auto_include=True), client)
        assert [s["id"] for s in result["shelf"]["sources"]] == ["s-1", "s-fj"]
        rpm = forgeshelf_shelf.run(_module(check_mode=True, format="rpm", slug="new", visibility="public", auto_include=True), client)
        assert rpm["shelf"]["package_format"] == "rpm"
        assert rpm["shelf"]["source_id"] is None

    def test_source_shelf_only_takes_visibility(self):
        managed = _shelf(id="sh-src", slug="gh-cli-cli", sourceId="s-1")
        client = FakeClient([managed])
        assert forgeshelf_shelf.run(_module(slug="gh-cli-cli", visibility="public"), client)["changed"] is True
        module = _module(slug="gh-cli-cli", name="Renamed")
        with pytest.raises(SystemExit):
            forgeshelf_shelf.run(module, FakeClient([managed]))
        assert "follows its source" in module.fail_json.call_args.kwargs["msg"]
        same = _module(slug="gh-cli-cli", name="Internal tools", sources=[_ref("cli", "cli")])
        assert forgeshelf_shelf.run(same, FakeClient([managed]))["changed"] is False

    def test_shelf_whose_sources_were_removed(self):
        module = _module(visibility="private")
        with pytest.raises(SystemExit):
            forgeshelf_shelf.run(module, FakeClient([_shelf(sources=[])]))
        assert "no source any more" in module.fail_json.call_args.kwargs["msg"]

    @pytest.mark.parametrize("own_key, wanted, path", [(None, "own", "POST"), ({"fingerprint": "A"}, "instance", "DELETE")])
    def test_signing_key_switch(self, own_key, wanted, path):
        client = FakeClient([_shelf(ownKey=own_key)])
        result = forgeshelf_shelf.run(_module(signing_key=wanted), client)
        assert result["changed"] is True
        assert client.writes() == [(path, "/shelves/sh-1/signing-key", None)]

    def test_signing_key_already_right(self):
        client = FakeClient([_shelf(ownKey={"fingerprint": "A"})])
        assert forgeshelf_shelf.run(_module(signing_key="own"), client)["changed"] is False


class TestRemove:
    def test_removes_a_shelf(self):
        client = FakeClient([_shelf()])
        assert forgeshelf_shelf.run(_module(state="absent"), client)["changed"] is True
        assert client.writes() == [("DELETE", "/shelves/sh-1", None)]

    def test_absent_shelf_is_idempotent(self):
        client = FakeClient([])
        assert forgeshelf_shelf.run(_module(state="absent"), client)["changed"] is False

    def test_same_slug_of_another_format_is_not_touched(self):
        client = FakeClient([_shelf(format="rpm")])
        assert forgeshelf_shelf.run(_module(state="absent"), client)["changed"] is False

    @pytest.mark.parametrize("shelf, slug", [(DEFAULT_APT, "default"), (_shelf(slug="gh-cli", sourceId="s-1"), "gh-cli")])
    def test_protected_shelves_are_kept(self, shelf, slug):
        module = _module(state="absent", slug=slug)
        client = FakeClient([shelf])
        with pytest.raises(SystemExit):
            forgeshelf_shelf.run(module, client)
        assert client.writes() == []


class TestInfo:
    def _module(self, **params):
        module = MagicMock()
        module.params = dict(dict(format=None, slug=None), **params)
        return module

    def test_lists_and_filters(self):
        client = FakeClient([DEFAULT_APT, _shelf(), _shelf(id="sh-rpm", format="rpm", slug="default")])
        assert len(forgeshelf_shelf_info.run(self._module(), client)["shelves"]) == 3
        result = forgeshelf_shelf_info.run(self._module(format="apt", slug="internal"), client)
        assert [s["id"] for s in result["shelves"]] == ["sh-1"]
        shelf = result["shelves"][0]
        assert shelf["sources"][0]["forge"] == "GitHub"
        assert shelf["channels"]["stable"]["published"]["published_at"] == "t"
        assert shelf["channels"]["prerelease"]["published"] is None
