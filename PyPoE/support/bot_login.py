"""Site-specific Bot Passwords, separate from preferences and run reports."""

import json
from collections.abc import Callable
from contextlib import contextmanager
from enum import StrEnum
from typing import TypeVar

T = TypeVar("T")
_KEYRING_ERROR = "Cannot access the OS keyring. Check that it is installed and unlocked."


def _call_keyring(call: Callable[..., T], *args: str) -> T:
    try:
        return call(*args)
    except Exception:
        # Native APIs raise platform-specific errors, potentially containing secrets.
        raise ValueError(_KEYRING_ERROR) from None


@contextmanager
def _vault():
    # Never fall back to a file, null backend or third-party plaintext keyring.
    try:
        import keyring
        from keyring.backends.chainer import ChainerBackend

        backend = keyring.get_keyring()
        candidates = backend.backends if isinstance(backend, ChainerBackend) else [backend]
        native = {
            "keyring.backends.Windows",
            "keyring.backends.macOS",
            "keyring.backends.SecretService",
            "keyring.backends.libsecret",
            "keyring.backends.kwallet",
        }
        vault = next(item for item in candidates if type(item).__module__ in native)
    except Exception:
        raise ValueError(_KEYRING_ERROR) from None
    yield vault


class BotLogin(StrEnum):
    READER = "PyPoE:poe2wiki.net:reader"
    READER_ONE = "PyPoE:poewiki.net:reader"
    PUBLISHER_ONE = "PyPoE:poewiki.net:publisher"
    PUBLISHER = "PyPoE:poe2wiki.net:publisher"

    def for_game(self, game: int) -> "BotLogin":
        from PyPoE.wiki.sites import SITES

        return BotLogin(f"PyPoE:{SITES[game].domain}:{self.value.rsplit(':', 1)[1]}")

    def save(self, user: str, password: str) -> None:
        with _vault() as vault:
            _call_keyring(vault.set_password, self.value, "login", json.dumps([user, password]))

    def load(self) -> tuple[str, str] | None:
        with _vault() as vault:
            raw = _call_keyring(vault.get_password, self.value, "login")
            if raw is None:
                return None
            pair = json.loads(raw)
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or not all(isinstance(s, str) and s for s in pair)
            ):
                msg = "Saved login is invalid"
                raise ValueError(msg)
            return pair[0], pair[1]

    def forget(self, *, expected: tuple[str, str] | None = None) -> bool:
        """Check the reviewed pair immediately before deletion. Keyrings lack atomic compare-and-delete.

        Returns:
            The computed value.
        """
        with _vault() as vault:
            raw = _call_keyring(vault.get_password, self.value, "login")
            if raw is None or (expected is not None and json.loads(raw) != list(expected)):
                return False
            _call_keyring(vault.delete_password, self.value, "login")
            return True
