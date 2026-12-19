"""Process exit statuses shared by the CLI and the repository tools.

Using a small enum keeps ``return 1`` from standing in for "the requested work
was not found" at every call site.
"""

from enum import IntEnum

__all__ = ["ExitCode"]


class ExitCode(IntEnum):
    """Exit status of a command or tool."""

    SUCCESS = 0
    FAILURE = 1
    INTERRUPTED = 130
