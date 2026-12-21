"""Site-specific Bot Passwords, separate from preferences and run reports."""

import json
from contextlib import contextmanager
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol, cast

from keyring.errors import KeyringError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

_KEYRING_ERROR = "Cannot access the OS keyring. Check that it is installed and unlocked."
_LOGIN_PARTS = 2
_KEYRING_FAILURES = (
    KeyringError,
    KeyError,
    OSError,
    RuntimeError,
    StopIteration,
    TypeError,
    ValueError,
)


class InvalidLoginError(ValueError, TypeError):
    """Saved keyring data is not a valid login pair."""


class _Vault(Protocol):
    def set_password(self, service: str, username: str, password: str) -> None:
        del self, service, username, password
        raise NotImplementedError

    def get_password(self, service: str, username: str) -> str | None:
        del self, service, username
        raise NotImplementedError

    def delete_password(self, service: str, username: str) -> None:
        del self, service, username
        raise NotImplementedError


def _call_keyring[T](call: Callable[..., T], *args: str) -> T:
    try:
        return call(*args)
    except _KEYRING_FAILURES:
        # Native APIs raise platform-specific errors, potentially containing secrets.
        raise ValueError(_KEYRING_ERROR) from None


def _native_vault() -> _Vault:
    try:
        import keyring
        from keyring.backends.chainer import ChainerBackend
    except ImportError:
        raise ValueError(_KEYRING_ERROR) from None
    try:
        backend = keyring.get_keyring()
    except _KEYRING_FAILURES:
        raise ValueError(_KEYRING_ERROR) from None
    candidates = backend.backends if isinstance(backend, ChainerBackend) else [backend]
    native = {
        "keyring.backends.Windows",
        "keyring.backends.macOS",
        "keyring.backends.SecretService",
        "keyring.backends.libsecret",
        "keyring.backends.kwallet",
    }
    try:
        vault = next(item for item in candidates if type(item).__module__ in native)
    except _KEYRING_FAILURES:
        raise ValueError(_KEYRING_ERROR) from None
    return cast(
        "_Vault", cast("object", vault)
    )  # cast: keyring decorators obscure the checked native backend methods.


@contextmanager
def _vault() -> Generator[_Vault]:
    # Never fall back to a file, null backend or third-party plaintext keyring.
    yield _native_vault()


class BotLogin(StrEnum):
    READER = "PyPoE:poe2wiki.net:reader"
    READER_ONE = "PyPoE:poewiki.net:reader"
    PUBLISHER_ONE = "PyPoE:poewiki.net:publisher"
    PUBLISHER = "PyPoE:poe2wiki.net:publisher"

    def for_game(self, game: int) -> BotLogin:
        from pypoe.support.sites import SITES

        return BotLogin(f"PyPoE:{SITES[game].domain}:{self.value.rsplit(':', 1)[1]}")

    def save(self, user: str, password: str) -> None:
        with _vault() as vault:
            _call_keyring(vault.set_password, self.value, "login", json.dumps([user, password]))

    def load(self) -> tuple[str, str] | None:
        with _vault() as vault:
            raw = _call_keyring(vault.get_password, self.value, "login")
            if raw is None:
                return None
            return _decode_login(raw)

    def forget(self, *, expected: tuple[str, str] | None = None) -> bool:
        """Check the reviewed pair immediately before deletion. Keyrings lack atomic compare-and-delete.

        Returns:
            The computed value.
        """
        with _vault() as vault:
            raw = _call_keyring(vault.get_password, self.value, "login")
            if raw is None:
                return False
            if expected is not None and _decode_login(raw) != expected:
                return False
            _call_keyring(vault.delete_password, self.value, "login")
            return True


def _decode_login(raw: str) -> tuple[str, str]:
    pair = cast("object", json.loads(raw))
    if not isinstance(pair, list):
        raise InvalidLoginError("Saved login is invalid")
    parts = cast("list[object]", pair)
    if len(parts) != _LOGIN_PARTS:
        raise ValueError("Saved login is invalid")
    user, password = parts
    if (
        not isinstance(user, str)
        or not bool(user)
        or not isinstance(password, str)
        or not bool(password)
    ):
        raise ValueError("Saved login is invalid")
    return user, password
