from unittest.mock import MagicMock

import pytest

from ansible_collections.forgeshelf.forgeshelf.plugins.module_utils.forgeshelf_client.source import (
    desired_rules,
    find_forge,
    find_source,
    normalize_name,
)
from ansible_collections.forgeshelf.forgeshelf.plugins.modules import forgeshelf_source

GITHUB = {"id": "f-gh", "name": "GitHub", "kind": "github", "webUrl": "https://github.com"}
CODEBERG = {"id": "f-cb", "name": "codeberg", "kind": "forgejo", "webUrl": "https://codeberg.org"}

SOURCE = {
    "id": "s-1",
    "forgeId": "f-gh",
    "owner": "cli",
    "repo": "cli",
    "enabled": True,
    "formats": ["deb", "rpm"],
    "architectures": ["amd64"],
    "includePattern": None,
    "excludePattern": None,
    "keepReleases": 5,
    "includePrereleases": False,
    "pollIntervalSecs": 3600,
    "lastPolledAt": None,
    "lastError": None,
}


class FakeClient:
    def __init__(self, sources=None, forges=None):
        self.sources = [dict(s) for s in (sources or [])]
        self.forges = forges if forges is not None else [GITHUB, CODEBERG]
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if (method, path) == ("GET", "/forges"):
            return self.forges
        if (method, path) == ("GET", "/sources"):
            return self.sources
        if method == "POST":
            body = dict(body)
            forge = find_forge(self.forges, body.pop("forge"))
            return dict(body, id="s-new", forgeId=forge["id"])
        if method == "PUT":
            return dict(body, id=path.rsplit("/", 1)[1], forgeId="f-gh")
        return None

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


def _module(check_mode=False, **params):
    defaults = dict(
        forge=None, owner="cli", repo="cli", id=None, state="present", enabled=None, formats=None,
        architectures=None, include_pattern=None, exclude_pattern=None, keep_releases=None,
        include_prereleases=None, poll_interval=None,
    )
    defaults.update(params)
    module = MagicMock()
    module.params = defaults
    module.check_mode = check_mode
    module.fail_json.side_effect = SystemExit
    return module


class TestHelpers:
    def test_normalize_name(self):
        assert normalize_name(" cli ", " cli.git.git ") == ("cli", "cli")

    def test_find_forge(self):
        assert find_forge([GITHUB, CODEBERG], None) == GITHUB
        assert find_forge([GITHUB, CODEBERG], "Codeberg") == CODEBERG
        assert find_forge([GITHUB], "gitlab") is None
        assert find_forge([], None) is None

    def test_find_source_ignores_case_and_forge(self):
        assert find_source([SOURCE], "f-gh", "CLI", "Cli.git") == SOURCE
        assert find_source([SOURCE], "f-cb", "cli", "cli") is None

    def test_desired_rules_keep_unset_options(self):
        current = {k: SOURCE[k] for k in desired_rules({}, None)}
        rules = desired_rules({"keep_releases": 10}, current)
        assert rules["keepReleases"] == 10
        assert rules["formats"] == ["deb", "rpm"]

    def test_desired_rules_normalize(self):
        rules = desired_rules(
            {"formats": ["rpm", "deb", "rpm"], "architectures": [" amd64", "", "aarch64"],
             "include_pattern": "  ", "keep_releases": 0},
            None,
        )
        assert rules["formats"] == ["deb", "rpm"]
        assert rules["architectures"] == ["aarch64", "amd64"]
        assert rules["includePattern"] is None
        assert rules["keepReleases"] is None
        assert rules["pollIntervalSecs"] == 3600


class TestModule:
    def test_creates_a_source(self):
        client = FakeClient()
        result = forgeshelf_source.run(_module(formats=["deb"]), client)
        assert result["changed"] is True
        method, path, body = client.writes()[0]
        assert (method, path) == ("POST", "/sources")
        assert body["formats"] == ["deb"]
        assert body["enabled"] is True
        assert result["source"]["forge"] == "GitHub"
        assert result["source"]["poll_interval"] == 3600

    def test_creation_needs_formats(self):
        module = _module()
        with pytest.raises(SystemExit):
            forgeshelf_source.run(module, FakeClient())
        assert "formats" in module.fail_json.call_args.kwargs["msg"]

    def test_unknown_forge_fails(self):
        module = _module(forge="gitlab", formats=["deb"])
        with pytest.raises(SystemExit):
            forgeshelf_source.run(module, FakeClient())
        assert "GitHub, codeberg" in module.fail_json.call_args.kwargs["msg"]

    def test_unchanged_source_is_idempotent(self):
        client = FakeClient([SOURCE])
        result = forgeshelf_source.run(
            _module(formats=["rpm", "deb"], architectures=["amd64"], keep_releases=5), client
        )
        assert result["changed"] is False
        assert client.writes() == []

    def test_updates_only_the_given_options(self):
        client = FakeClient([SOURCE])
        result = forgeshelf_source.run(_module(include_prereleases=True), client)
        assert result["changed"] is True
        method, path, body = client.writes()[0]
        assert (method, path) == ("PUT", "/sources/s-1")
        assert body["includePrereleases"] is True
        assert body["formats"] == ["deb", "rpm"]
        assert body["keepReleases"] == 5
        assert "forge" not in body

    def test_case_change_renames(self):
        client = FakeClient([SOURCE])
        result = forgeshelf_source.run(_module(owner="CLI"), client)
        assert result["changed"] is True
        assert client.writes()[0][2]["owner"] == "CLI"

    def test_check_mode_writes_nothing(self):
        for module, sources in (
            (_module(check_mode=True, formats=["deb"]), []),
            (_module(check_mode=True, keep_releases=9), [SOURCE]),
            (_module(check_mode=True, state="absent"), [SOURCE]),
        ):
            client = FakeClient(sources)
            assert forgeshelf_source.run(module, client)["changed"] is True
            assert client.writes() == []

    def test_removes_a_source(self):
        client = FakeClient([SOURCE])
        result = forgeshelf_source.run(_module(state="absent"), client)
        assert result["changed"] is True
        assert client.writes() == [("DELETE", "/sources/s-1", None)]

    def test_absent_source_is_idempotent(self):
        client = FakeClient([])
        assert forgeshelf_source.run(_module(state="absent"), client)["changed"] is False

    def test_source_of_another_forge_is_not_touched(self):
        client = FakeClient([dict(SOURCE, forgeId="f-cb")])
        forgeshelf_source.run(_module(formats=["deb"]), client)
        assert client.writes()[0][0] == "POST"


class TestValidation:
    @pytest.mark.parametrize(
        "params, message",
        [
            ({"keep_releases": -1}, "keep_releases"),
            ({"keep_releases": 1001}, "keep_releases"),
            ({"poll_interval": 60}, "poll_interval"),
            ({"poll_interval": 604801}, "poll_interval"),
            ({"architectures": ["x86-64"]}, "architectures"),
            ({"owner": "-cli"}, "owner"),
            ({"owner": "group/sub group"}, "owner"),
            ({"repo": "a" * 101}, "repo"),
        ],
    )
    def test_invalid_options_fail_before_any_request(self, params, message):
        module = _module(check_mode=True, formats=["deb"], **params)
        client = FakeClient()
        with pytest.raises(SystemExit):
            forgeshelf_source.run(module, client)
        assert message in module.fail_json.call_args.kwargs["msg"]
        assert client.calls == []

    @pytest.mark.parametrize(
        "params",
        [{"keep_releases": 0}, {"keep_releases": 1000}, {"poll_interval": 300}, {"owner": "group/sub"}],
    )
    def test_valid_bounds_pass(self, params):
        assert forgeshelf_source.run(_module(formats=["deb"], **params), FakeClient())["changed"] is True


class TestLookup:
    def test_exact_case_is_preferred(self):
        upper = dict(SOURCE, id="s-upper", owner="Cli")
        client = FakeClient([upper, SOURCE])
        forgeshelf_source.run(_module(state="absent"), client)
        assert client.writes() == [("DELETE", "/sources/s-1", None)]

    def test_create_sends_the_whole_rule_set(self):
        client = FakeClient()
        forgeshelf_source.run(_module(formats=["deb"]), client)
        assert client.writes()[0][2] == {
            "forge": "GitHub",
            "owner": "cli",
            "repo": "cli",
            "enabled": True,
            "formats": ["deb"],
            "architectures": [],
            "includePattern": None,
            "excludePattern": None,
            "keepReleases": None,
            "includePrereleases": False,
            "pollIntervalSecs": 3600,
        }

    def test_check_mode_reports_the_change(self):
        client = FakeClient([SOURCE])
        result = forgeshelf_source.run(_module(check_mode=True, keep_releases=9), client)
        assert result["diff"]["before"]["keep_releases"] == 5
        assert result["diff"]["after"]["keep_releases"] == 9
        assert result["source"]["keep_releases"] == 9


class TestRemoveById:
    def test_removes_a_source_of_an_unconfigured_forge(self):
        orphan = dict(SOURCE, id="s-orphan", forgeId="f-gone")
        client = FakeClient([SOURCE, orphan])
        result = forgeshelf_source.run(_module(owner=None, repo=None, id="s-orphan", state="absent"), client)
        assert result["changed"] is True
        assert result["diff"]["before"]["forge"] is None
        assert client.writes() == [("DELETE", "/sources/s-orphan", None)]

    def test_unknown_id_is_idempotent(self):
        client = FakeClient([SOURCE])
        result = forgeshelf_source.run(_module(owner=None, repo=None, id="s-gone", state="absent"), client)
        assert result["changed"] is False
        assert client.writes() == []

    def test_id_needs_state_absent(self):
        module = _module(owner=None, repo=None, id="s-1")
        with pytest.raises(SystemExit):
            forgeshelf_source.run(module, FakeClient([SOURCE]))
        assert "state=absent" in module.fail_json.call_args.kwargs["msg"]

    def test_owner_and_repo_are_needed_without_id(self):
        module = _module(owner=None)
        with pytest.raises(SystemExit):
            forgeshelf_source.run(module, FakeClient())
        assert "owner and repo" in module.fail_json.call_args.kwargs["msg"]


class TestFollowUps:
    @pytest.mark.parametrize("params", [{"owner": "grp\n/sub"}, {"architectures": ["amd64\nx"]}])
    def test_newlines_are_refused(self, params):
        module = _module(formats=["deb"], **params)
        client = FakeClient()
        with pytest.raises(SystemExit):
            forgeshelf_source.run(module, client)
        assert "must be" in module.fail_json.call_args.kwargs["msg"]
        assert client.calls == []

    def test_empty_id_is_refused(self):
        module = _module(owner=None, repo=None, id=" ", state="absent")
        with pytest.raises(SystemExit):
            forgeshelf_source.run(module, FakeClient([SOURCE]))
        assert "id must not be empty" in module.fail_json.call_args.kwargs["msg"]

    def test_absent_on_an_unknown_forge_changes_nothing(self):
        client = FakeClient([SOURCE])
        result = forgeshelf_source.run(_module(forge="gitlab", state="absent"), client)
        assert result["changed"] is False
        assert client.writes() == []

    def test_missing_owner_is_reported_before_name_checks(self):
        module = _module(owner="")
        with pytest.raises(SystemExit):
            forgeshelf_source.run(module, FakeClient())
        assert "owner and repo are required" in module.fail_json.call_args.kwargs["msg"]
