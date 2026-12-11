"""special containers

special containers
"""

from collections.abc import Iterable, Sequence
from typing import ClassVar, Generic, Self, SupportsIndex, TypeVar, overload

__all__ = ["Record", "TypedContainerMeta", "TypedContainerMixin", "TypedList"]

_ContainerT = TypeVar("_ContainerT", bound="TypedContainerMixin")


class Record:
    # Concrete records declare their own slots. This declaration only tells type
    # checkers the attribute exists, so the shared methods can read
    # ``self.__slots__`` without guessing.
    __slots__: ClassVar[Sequence[str]]

    def __str__(self) -> str:
        return repr(self)

    def __repr__(self) -> str:
        out: list[str] = []
        for attr in self.__slots__:
            out.append("%s=%s" % (attr, repr(getattr(self, attr))))

        return "%s(%s)" % (type(self).__name__, ", ".join(out))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, type(self)):
            return object.__eq__(self, other)

        return all(getattr(self, attr) == getattr(other, attr) for attr in self.__slots__)

    def __ne__(self, other: object) -> bool:
        if not isinstance(other, type(self)):
            return object.__ne__(self, other)

        return all(getattr(self, attr) != getattr(other, attr) for attr in self.__slots__)


def _accepted_types(value: object) -> tuple[type[object], ...]:
    """Normalize a declared ``ACCEPTED_TYPES`` value to a tuple of types."""
    if isinstance(value, type):
        return (value,)
    if isinstance(value, Iterable):
        accepted = tuple(value)
        for entry in accepted:
            if not isinstance(entry, type):
                raise ValueError("Every type in ACCEPTED_TYPES Iterable must be a type")
        return accepted
    raise ValueError("ACCEPTED_TYPES must be a type or Iterable of types")


class TypedContainerMeta(type):
    def __new__(
        mcls: type["TypedContainerMeta"],
        name: str,
        bases: tuple[type[object], ...],
        namespace: dict[str, object],
    ) -> "TypedContainerMeta":
        if "ACCEPTED_TYPES" not in namespace:
            raise ValueError("ACCEPTED_TYPES is required.")

        value = namespace["ACCEPTED_TYPES"]
        if value is None:
            raise ValueError("ACCEPTED_TYPES must not be None.")

        namespace["ACCEPTED_TYPES"] = _accepted_types(value)

        return type.__new__(mcls, name, bases, namespace)


class TypedContainerMixin:
    ACCEPTED_TYPES: ClassVar[type[object] | tuple[type[object], ...] | None] = None

    def _declared_types(self) -> tuple[type[object], ...]:
        accepted = self.ACCEPTED_TYPES
        if accepted is None:
            raise TypeError('"%s" must declare ACCEPTED_TYPES.' % type(self).__name__)
        return _accepted_types(accepted)

    def _is_cls(self: _ContainerT, obj: object) -> _ContainerT:
        if not isinstance(obj, type(self)):
            raise TypeError(
                '"%s" instance can only be added to another "%s" instance.'
                % (
                    type(self).__name__,
                    type(self).__name__,
                )
            )
        return obj

    def _is_acceptable(self, obj: object) -> None:
        accepted = self._declared_types()
        if not isinstance(obj, accepted):
            raise TypeError(
                '"%s" instance only accepts "%s" instances.'
                % (
                    type(self).__name__,
                    ", ".join([t.__name__ for t in accepted]),
                )
            )


T = TypeVar("T")


class TypedList(list[T], TypedContainerMixin, Generic[T]):
    def __init__(self, iterable: Iterable[T] = ()) -> None:
        # list.__init__ would bypass ACCEPTED_TYPES; route items through extend.
        super().__init__()
        self.extend(iterable)

    def __add__(self, other: object) -> list[T]:
        return list.__add__(self, self._is_cls(other))

    def __iadd__(self, other: object) -> Self:
        list.__iadd__(self, self._is_cls(other))
        return self

    @overload
    def __setitem__(self, key: SupportsIndex, value: object, /) -> None: ...

    @overload
    def __setitem__(self, key: slice, value: Iterable[object], /) -> None: ...

    def __setitem__(self, key: SupportsIndex | slice, value: object, /) -> None:
        if isinstance(key, slice):
            self._set_slice(key, value)
        else:
            self._is_acceptable(value)
            list.__setitem__(self, key, value)

    def _set_slice(self, key: slice, value: object) -> None:
        if not isinstance(value, Iterable):
            raise TypeError("can only assign an iterable")
        items = list(value)
        for item in items:
            self._is_acceptable(item)
        list.__setitem__(self, key, items)

    def append(self, p_object: T) -> None:
        self._is_acceptable(p_object)
        list.append(self, p_object)

    def extend(self, iterable: Iterable[T]) -> None:
        for item in iterable:
            self._is_acceptable(item)
        list.extend(self, iterable)

    def insert(self, index: SupportsIndex, p_object: T) -> None:
        self._is_acceptable(p_object)
        list.insert(self, index, p_object)
