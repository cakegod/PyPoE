#!/bin/sh
cd "$(dirname "$0")" || exit 1
# Finder does not load the user's shell profile.
PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export PATH
if command -v uv >/dev/null 2>&1; then
    echo "Starting PyPoE. The first run downloads the tools it needs."
    uv run --locked --no-dev pypoe start
    result=$?
else
    echo "PyPoE uses uv to set up Python and its tools."
    echo "Install uv from https://docs.astral.sh/uv/getting-started/installation/"
    echo "Then open this file again."
    result=1
fi
if [ -t 0 ]; then
    printf '\nPress Enter to close. '
    read -r answer
fi
exit "$result"
