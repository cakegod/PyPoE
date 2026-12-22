"""Tests for pypoe.game.formats.table_paths."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pypoe.game.formats.table_paths import find_table, table_candidates, table_key


@pytest.mark.ported("table_paths.goose")
def test_windows_separators_resolve_like_client_paths() -> None:
    assert table_key(r"Data\Balance\Foo.datc64") == "Foo.dat"
    assert table_key("Data/Foo.dat64") == "Foo.dat"
    assert table_candidates(r"Data\Foo.dat64", sequel=2) == ("Data/Foo.dat64",)
    assert table_candidates(r"Data\Balance\Foo.datc64", sequel=2) == ("Data/Balance/Foo.datc64",)

    seen: list[str] = []

    def read(path: str) -> str:
        seen.append(path)
        return path

    path, result = find_table(r"Data\Foo.dat64", read, sequel=2)
    assert (path, result) == ("Data/Foo.dat64", "Data/Foo.dat64")
    assert seen == ["Data/Foo.dat64"]


@given(
    st.lists(
        st.text(alphabet=st.characters(categories=("Lu", "Ll", "Nd")), min_size=1, max_size=32),
        min_size=2,
        max_size=6,
    )
)
@pytest.mark.ported("table_paths.goose")
def test_exact_paths_never_fall_back_to_a_bare_name(parts: list[str]) -> None:
    client = "/".join(parts) + ".datc64"
    windows = client.replace("/", "\\")
    assert table_key(client) == table_key(windows)
    assert table_candidates(windows) == table_candidates(client) == (client,)
