import pytest

from PyPoE.game.formats.identity import GameId
from PyPoE.wiki.game_id import game_id


def test_game_id_returns_a_game_id() -> None:
    value = game_id({"Id": "Metadata/Items/Test"})

    assert value == GameId("Metadata/Items/Test")
    assert isinstance(value, str)


def test_game_id_rejects_a_non_string_id() -> None:
    with pytest.raises(TypeError, match="column 'Id'"):
        game_id({"Id": 7})
