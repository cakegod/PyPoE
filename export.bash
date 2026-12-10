#!/usr/bin/env bash
# Compatibility entry point; the implementation lives with the legacy tools.
exec bash "$(dirname "${BASH_SOURCE[0]}")/tools/legacy/export.bash" "$@"
