"""
CLI Core

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/core.py                                                |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

CLI core utility classes and functions.

Agreement
===============================================================================

See PyPoE/LICENSE

TODO-List
===============================================================================

- Virtual Terminal?
- console output formatting/linebreaks

Documentation
===============================================================================

Classes
-------------------------------------------------------------------------------

.. autoclass:: Msg

.. autoclass:: OutputHook

Functions
-------------------------------------------------------------------------------

.. autofunction:: run

.. autofunction:: console
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import sys
import traceback
import warnings
from contextvars import ContextVar
from enum import Enum
from time import strftime

# 3rd Party
from colorama import Fore, Style, colorama_text
from validate import ValidateError

from PyPoE.cli.config import ConfigError

# =============================================================================
# Globals
# =============================================================================

__all__ = ["Msg", "OutputHook", "run", "console"]

# =============================================================================
# Classes
# =============================================================================


class Msg(Enum):
    """
    Used for :py:func`console` function.

    Parameters
    ----------
    default
        default
    warning
        yellow warning message
    error
        red error message
    """

    default = Style.RESET_ALL
    error = Style.BRIGHT + Fore.RED
    warning = Style.BRIGHT + Fore.YELLOW


class OutputHook:
    """
    Warning hook to reformat / restyle warning messages properly.
    """

    def __init__(self, show_warning):
        self._orig_show_warning = show_warning
        self._orig_format_warning = warnings.formatwarning
        warnings.formatwarning = self.format_warning
        warnings.showwarning = self.show_warning

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        warnings.formatwarning = self._orig_format_warning
        warnings.showwarning = self._orig_show_warning

    def format_warning(self, message, category, filename, lineno, line=None):
        kwargs = {
            "message": message,
            "category": category.__name__,
            "filename": filename,
            "lineno": lineno,
            "line": line,
        }
        f = "%(filename)s:%(lineno)s:\n%(category)s: %(message)s\n" % kwargs
        return console(f, msg=Msg.warning, rtr=True)

    #
    def show_warning(self, *args, **kwargs):
        self._orig_show_warning(*args, **kwargs)


# =============================================================================
# Functions
# =============================================================================

_quiet = ContextVar("pypoe_quiet", default=False)


def run(parser, config, argv=None):
    """Run one command. Restrict console and warning changes to its lifetime."""
    with colorama_text(), warnings.catch_warnings(), OutputHook(warnings.showwarning):
        args = parser.parse_args(argv)
        if not hasattr(args, "func"):
            parser.print_help()
            sys.exit(0)

        token = _quiet.set(args.quiet)
        try:
            if args.quiet:
                warnings.simplefilter("ignore")
            if args.mem:
                import resource

                limit = args.mem * 1024 * 1024
                console(f"memory limit {limit} bytes")
                resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
            args.config = config
            code = args.func(args)
        except (ConfigError, ValidateError) as error:
            console(str(error), msg=Msg.error)
            code = -1
        except Exception:
            console(traceback.format_exc(), msg=Msg.error)
            code = -1
        finally:
            _quiet.reset(token)
        sys.exit(code)


def console(message, msg=Msg.default, rtr=False, raw=False):
    """
    Send the specified messge to console

    Parameters
    ----------
    message : str
        Message to send
    msg : Msg
        Message type
    rtr : bool
        Return message instead of printing
    raw : bool
        Skip timestamp/colour formatting

    Returns
    -------
    None or str
        if rtr is specified returns formatted message, None otherwise
    """
    if raw:
        f = message
    else:
        f = msg.value + strftime("%X ") + message + Msg.default.value
    if rtr:
        return f
    if not _quiet.get() or msg == Msg.error:
        print(f)
