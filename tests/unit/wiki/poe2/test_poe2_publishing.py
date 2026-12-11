from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PyPoE.wiki.poe2.page import PageCandidate, PageResult
from PyPoE.wiki.poe2.publisher import WikiHandler


def _export(
    *, dry_run=True, wiki_diff=False, wiki_threads=1, purge_cache="all", manual_revert=False
):
    page = Mock()
    page.name = "Example"
    page.exists = True
    page.text.return_value = "old content"
    page.revisions.return_value = [
        {
            "comment": "manual revert" if manual_revert else "PyPoE/ExporterBot/version",
            "*": "old content",
        },
        {"comment": "previous edit", "*": "new content" if manual_revert else "older content"},
    ]
    page.save.return_value = {"result": "Success"}
    data_page = Mock()
    data_page.name = "Example data"
    data_page.exists = True
    site = Mock(pages={page.name: page, data_page.name: data_page})
    client = Mock()
    client.Site.return_value = site
    args = SimpleNamespace(
        dry_run=dry_run,
        wiki_diff=wiki_diff,
        wiki_threads=wiki_threads,
        wiki_url="offline-fake",
        wiki_sleep=0,
        purge_cache=purge_cache,
        quiet=False,
        only_existing=True,
        user="user",
        password="password",  # noqa: S106 - Fake wiki credentials.
        wiki_message="",
        write=False,
    )
    handler = WikiHandler()
    handler._version_string = "test"
    handler.handle(
        mwclient=client,
        result=[
            PageResult(
                "new content",
                candidates=(PageCandidate(page.name, data_pages=(data_page.name,)),),
                wiki_message="Test",
            )
        ],
        cmdargs=args,
        parser=None,
        out_dir=None,
    )
    return client, site, page, data_page


def test_plain_dry_run_never_constructs_site(capsys):
    client, _, _, _ = _export()
    client.Site.assert_not_called()
    assert "new content" in capsys.readouterr().out


@pytest.mark.parametrize("wiki_threads", [1, 2])
def test_dry_run_diff_reads_but_never_mutates(wiki_threads, capsys):
    client, site, page, data_page = _export(wiki_diff=True, wiki_threads=wiki_threads)
    client.Site.assert_called_once()
    page.text.assert_called()
    for method in (site.login, page.save, page.touch, page.purge, data_page.touch):
        method.assert_not_called()
    output = capsys.readouterr()
    assert output.err.count("Ignoring --wiki-purge-cache") == 1
    assert "+new content" in output.out


@pytest.mark.parametrize("purge_cache", ["all", "edit"])
def test_publish_still_saves_and_purges(purge_cache):
    _, site, page, data_page = _export(dry_run=False, purge_cache=purge_cache)
    site.login.assert_called_once()
    page.save.assert_called_once_with(text="new content", summary="PyPoE/ExporterBot/test: Test")
    page.touch.assert_called_once()
    page.purge.assert_called_once()
    data_page.touch.assert_called_once()


def test_publish_preserves_a_manual_revert(capsys):
    _, _, page, _ = _export(dry_run=False, manual_revert=True, purge_cache=None)
    page.save.assert_not_called()
    assert "would be a manual revert" in capsys.readouterr().err
