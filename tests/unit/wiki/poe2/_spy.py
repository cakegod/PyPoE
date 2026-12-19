"""Typed call recorders for tests that need mock-like assertions."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar, cast, final

T = TypeVar("T")


@dataclass(frozen=True)
class Call:
    args: tuple[object, ...]
    kwargs: dict[str, object]


class _Assertions:
    calls: list[Call]

    def __init__(self) -> None:
        self.calls = []

    @property
    def called(self) -> bool:
        return bool(self.calls)

    @property
    def call_count(self) -> int:
        return len(self.calls)

    @property
    def call_args(self) -> Call | None:
        return self.calls[-1] if self.calls else None

    @property
    def call_args_list(self) -> list[Call]:
        return self.calls

    def reset_mock(self) -> None:
        self.calls.clear()

    def assert_not_called(self) -> None:
        assert not self.calls

    def assert_called_once(self) -> None:
        assert len(self.calls) == 1

    def assert_called_once_with(self, *args: object, **kwargs: object) -> None:
        assert len(self.calls) == 1
        call = self.calls[0]
        assert call.args == args
        assert call.kwargs == kwargs


@final
class VoidSpy(_Assertions):
    def __init__(
        self,
        *,
        side_effect: Callable[..., None] | BaseException | None = None,
        wraps: Callable[..., None] | None = None,
    ) -> None:
        super().__init__()
        self._side_effect = side_effect
        self._wraps = wraps
        self._effect_index = 0

    @property
    def side_effect(self) -> Callable[..., None] | BaseException | None:
        return self._side_effect

    @side_effect.setter
    def side_effect(self, value: Callable[..., None] | BaseException | None) -> None:
        self._side_effect = value

    def __call__(self, *args: object, **kwargs: object) -> None:
        self.calls.append(Call(args, kwargs))
        effect = self._side_effect
        if isinstance(effect, BaseException):
            raise effect
        if effect is not None:
            effect(*args, **kwargs)
        elif self._wraps is not None:
            self._wraps(*args, **kwargs)


@final
class Spy(_Assertions, Generic[T]):
    def __init__(
        self,
        *,
        return_value: T | None = None,
        side_effect: Callable[..., T] | BaseException | Sequence[T | BaseException] | None = None,
        wraps: Callable[..., T] | None = None,
    ) -> None:
        super().__init__()
        self._return_value = return_value
        self._side_effect = side_effect
        self._wraps = wraps
        self._effect_index = 0

    @property
    def return_value(self) -> T:
        assert self._return_value is not None
        return self._return_value

    @return_value.setter
    def return_value(self, value: T | None) -> None:
        self._return_value = value

    @property
    def side_effect(self) -> Callable[..., T] | BaseException | Sequence[T | BaseException] | None:
        return self._side_effect

    @side_effect.setter
    def side_effect(
        self, value: Callable[..., T] | BaseException | Sequence[T | BaseException] | None
    ) -> None:
        self._side_effect = value
        self._effect_index = 0

    def __call__(self, *args: object, **kwargs: object) -> T:
        self.calls.append(Call(args, kwargs))
        effect = self._side_effect
        if isinstance(effect, BaseException):
            raise effect
        if isinstance(effect, Sequence) and not isinstance(effect, (str, bytes)):
            item = effect[self._effect_index]
            self._effect_index += 1
            if isinstance(item, BaseException):
                raise item
            return cast("T", item)
        if effect is not None and not isinstance(effect, Sequence):
            return effect(*args, **kwargs)
        if self._wraps is not None:
            return self._wraps(*args, **kwargs)
        value = self._return_value
        if value is None:
            msg = "Spy has no return value"
            raise RuntimeError(msg)
        return value


@final
class MaybeStrSpy(_Assertions):
    def __init__(
        self,
        *,
        return_value: str | None = None,
        side_effect: Callable[..., str | None] | BaseException | None = None,
    ) -> None:
        super().__init__()
        self._return_value = return_value
        self._side_effect = side_effect

    @property
    def return_value(self) -> str | None:
        return self._return_value

    @return_value.setter
    def return_value(self, value: str | None) -> None:
        self._return_value = value

    @property
    def side_effect(self) -> Callable[..., str | None] | BaseException | None:
        return self._side_effect

    @side_effect.setter
    def side_effect(self, value: Callable[..., str | None] | BaseException | None) -> None:
        self._side_effect = value

    def __call__(self, *args: object, **kwargs: object) -> str | None:
        self.calls.append(Call(args, kwargs))
        effect = self._side_effect
        if isinstance(effect, BaseException):
            raise effect
        if callable(effect):
            return effect(*args, **kwargs)
        return self._return_value


@final
class FakeIndex:
    @staticmethod
    def get_file_record(path: str) -> object:
        del path
        return object()


@final
class Bundle:
    dds: Spy[bytes]
    index: FakeIndex

    def __init__(self) -> None:
        self.dds = Spy(return_value=b"")
        self.index = FakeIndex()


@final
class FakeDataContext:
    game: int
    file_system: object
    rr: object

    def __init__(
        self,
        base_path: object,
        language: object,
        patch: object = None,
        *,
        game: int = 2,
    ) -> None:
        del base_path, language, patch
        self.game = game
        self.file_system = object()
        self.rr = {}
