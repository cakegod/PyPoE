"""Tests for pypoe.game.formats.table_paths."""

from pypoe.game.formats.table_paths import find_table, table_candidates, table_key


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
