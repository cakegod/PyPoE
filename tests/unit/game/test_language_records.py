import struct

import pytest

from pypoe.game.formats.languages import LanguageRecord, read_languages


def _record(index: int, *strings: str) -> bytes:
    return (
        struct.pack("<I", index)
        + "".join(text + "\0" for text in strings).encode("utf-16-le")
        + struct.pack("<III", 0, 1, 0)
    )


def test_inline_languages_preserve_native_text_empty_codes_and_unidentified_words() -> None:
    raw = (
        struct.pack("<I", 2)
        + _record(0, "French", "Français", "fr", "")
        + _record(1, "Japanese", "日本語", "ja-JP", "jp")
    )
    assert read_languages(raw) == [
        LanguageRecord(0, "French", "Français", "fr", "", (0, 1, 0)),
        LanguageRecord(1, "Japanese", "日本語", "ja-JP", "jp", (0, 1, 0)),
    ]
    for length in range(len(raw)):
        with pytest.raises(ValueError, match=r"Truncated|Unterminated"):
            assert read_languages(raw[:length]) is not None
    with pytest.raises(ValueError, match="trailing"):
        assert read_languages(raw + b"\x00") is not None
    with pytest.raises(ValueError, match="language ID"):
        assert read_languages(raw[:4] + struct.pack("<I", 1) + raw[8:]) is not None
