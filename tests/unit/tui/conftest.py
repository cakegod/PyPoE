"""Never consult a developer's real Wiki credentials when starting a test shell."""

import pytest

from pypoe.support import bot_login


class _UnavailableKeyringError(ValueError):
    def __init__(self) -> None:
        super().__init__("No test keyring configured")


@pytest.fixture(autouse=True)
def isolated_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    # Exercise the app theme by default. Monochrome tests opt in explicitly.
    monkeypatch.delenv("NO_COLOR", raising=False)

    def unavailable() -> None:
        raise _UnavailableKeyringError

    monkeypatch.setattr(bot_login, "_vault", unavailable)
