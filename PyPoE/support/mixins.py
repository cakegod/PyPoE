"""Represent objects using their constructor arguments and selected attributes."""

import inspect
from collections import OrderedDict

__all__ = ["ReprMixin"]


class ReprMixin:
    """Build a repr from attributes named after constructor parameters.

    Map names with _REPR_ARGUMENTS_TO_ATTRIBUTES or use _REPR_PRIVATE_ATTRIBUTES
    to try a leading underscore. _REPR_ARGUMENTS_IGNORE skips parameters and
    _REPR_ARGUMENTS_IGNORE_MISSING skips names outside a nonempty mapping.
    _REPR_EXTRA_ATTRIBUTES maps additional labels to attribute names, with
    None meaning the label itself.
    """

    _REPR_PRIVATE_ATTRIBUTES = False
    _REPR_ARGUMENTS_IGNORE_MISSING = False
    _REPR_ARGUMENTS_TO_ATTRIBUTES = {}
    _REPR_ARGUMENTS_IGNORE = set()
    _REPR_EXTRA_ATTRIBUTES = OrderedDict()

    def __get_repr_obj(self, name, test_private):
        if not hasattr(self, name):
            if test_private and self._REPR_PRIVATE_ATTRIBUTES:
                name = "_" + name
                if not hasattr(self, name):
                    return
            else:
                return

        return repr(getattr(self, name))

    def __repr__(self):
        args = []
        for name, parameter in inspect.signature(self.__init__).parameters.items():
            if parameter.kind == inspect.Parameter.POSITIONAL_ONLY:
                continue

            if name in self._REPR_ARGUMENTS_IGNORE:
                continue

            test_private = True
            if self._REPR_ARGUMENTS_TO_ATTRIBUTES:
                if name in self._REPR_ARGUMENTS_TO_ATTRIBUTES:
                    name = self._REPR_ARGUMENTS_TO_ATTRIBUTES[name]
                    test_private = False
                elif self._REPR_ARGUMENTS_IGNORE_MISSING:
                    continue
            s = self.__get_repr_obj(name, test_private)

            if s is None:
                continue

            args.append("%s=%s" % (parameter.name, s))

        for k, v in self._REPR_EXTRA_ATTRIBUTES.items():
            args.append("%s=%s" % (k, self.__get_repr_obj(v or k, False)))

        return "%s<%s>(%s)" % (
            self.__class__.__name__,
            hex(id(self)),
            ", ".join(args),
        )
