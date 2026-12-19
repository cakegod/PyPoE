"""Represent objects using their constructor arguments and selected attributes."""

import inspect
from typing import ClassVar

from typing_extensions import override

__all__ = ["ReprMixin"]


class ReprMixin:
    """Build a repr from attributes named after constructor parameters.

    Map names with _REPR_ARGUMENTS_TO_ATTRIBUTES or use _REPR_PRIVATE_ATTRIBUTES
    to try a leading underscore. _REPR_ARGUMENTS_IGNORE skips parameters and
    _REPR_ARGUMENTS_IGNORE_MISSING skips names outside a nonempty mapping.
    _REPR_EXTRA_ATTRIBUTES maps additional labels to attribute names, with
    None meaning the label itself.
    """

    __slots__: ClassVar[tuple[str, ...]] = ()
    _REPR_PRIVATE_ATTRIBUTES: ClassVar[bool] = False
    _REPR_ARGUMENTS_IGNORE_MISSING: ClassVar[bool] = False
    _REPR_ARGUMENTS_TO_ATTRIBUTES: ClassVar[dict[str, str]] = {}
    _REPR_ARGUMENTS_IGNORE: ClassVar[set[str]] = set()
    _REPR_EXTRA_ATTRIBUTES: ClassVar[dict[str, str | None]] = {}

    @override
    def __repr__(self) -> str:
        args: list[str] = []
        missing = object()
        names = self._REPR_ARGUMENTS_TO_ATTRIBUTES
        for name, parameter in inspect.signature(self.__init__).parameters.items():
            if (
                parameter.kind == inspect.Parameter.POSITIONAL_ONLY
                or name in self._REPR_ARGUMENTS_IGNORE
            ):
                continue
            if names and self._REPR_ARGUMENTS_IGNORE_MISSING and name not in names:
                continue
            value = getattr(self, names.get(name, name), missing)
            if value is missing and self._REPR_PRIVATE_ATTRIBUTES and name not in names:
                value = getattr(self, "_" + name, missing)
            if value is not missing:
                args.append(f"{name}={value!r}")
        for label, attr in self._REPR_EXTRA_ATTRIBUTES.items():
            args.append(f"{label}={getattr(self, attr or label, None)!r}")
        return f"{type(self).__name__}<{id(self):#x}>({', '.join(args)})"
