"""Never consult a developer's real Wiki credentials when starting a test shell."""

import pytest

from PyPoE.support import bot_login


@pytest.fixture(autouse=True)
def isolated_keyring(monkeypatch):
    # Exercise the app theme by default. Monochrome tests opt in explicitly.
    monkeypatch.delenv("NO_COLOR", raising=False)

    def unavailable():
        raise ValueError("No test keyring configured")

    monkeypatch.setattr(bot_login, "_vault", unavailable)
