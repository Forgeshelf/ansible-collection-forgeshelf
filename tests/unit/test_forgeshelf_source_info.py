from unittest.mock import MagicMock

import pytest

from ansible_collections.forgeshelf.forgeshelf.plugins.modules import forgeshelf_source_info

from .test_forgeshelf_source import CODEBERG, SOURCE, FakeClient


def _module(**params):
    module = MagicMock()
    module.params = dict(dict(forge=None, owner=None, repo=None), **params)
    module.fail_json.side_effect = SystemExit
    return module


SOURCES = [
    SOURCE,
    dict(SOURCE, id="s-2", repo="gh"),
    dict(SOURCE, id="s-3", forgeId="f-cb", owner="forgejo", repo="forgejo"),
]


def test_lists_every_source_with_its_forge():
    result = forgeshelf_source_info.run(_module(), FakeClient(SOURCES))
    assert [s["id"] for s in result["sources"]] == ["s-1", "s-2", "s-3"]
    assert [s["forge"] for s in result["sources"]] == ["GitHub", "GitHub", "codeberg"]
    assert result["forges"][1]["web_url"] == "https://codeberg.org"
    assert result["changed"] is False


def test_filters_like_the_source_module():
    result = forgeshelf_source_info.run(_module(owner=" CLI ", repo="Cli.git"), FakeClient(SOURCES))
    assert [s["id"] for s in result["sources"]] == ["s-1"]


def test_filters_by_forge():
    result = forgeshelf_source_info.run(_module(forge="Codeberg"), FakeClient(SOURCES))
    assert [s["id"] for s in result["sources"]] == ["s-3"]


def test_unknown_forge_fails():
    with pytest.raises(SystemExit):
        forgeshelf_source_info.run(_module(forge="gitlab"), FakeClient(SOURCES, forges=[CODEBERG]))


def test_source_of_an_unconfigured_forge_has_no_forge_name():
    orphan = dict(SOURCE, forgeId="f-gone")
    result = forgeshelf_source_info.run(_module(), FakeClient([orphan]))
    assert result["sources"][0]["forge"] is None
