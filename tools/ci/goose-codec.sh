#!/usr/bin/env bash
# Build only pyooz's GPL native sources, never the Python extension or setup.py.
set -euo pipefail
cd .cache/goose
version=0.0.8
sha=98916331773493764483bc6448c9c6166bf2440939abe77cd140509038cc3adf
if [[ ! -f ooz/ooz.tgz ]]; then
    mkdir -p ooz
    curl -qfsSL "https://files.pythonhosted.org/packages/97/95/025dc21dbfe92855d6ab7b3c960159a682f647f71ac748714f0512695af6/pyooz-$version.tar.gz" -o ooz/ooz.tgz
fi
echo "$sha  ooz/ooz.tgz" | sha256sum -c -
tar -xzf ooz/ooz.tgz -C ooz --strip-components=1 "pyooz-$version/ooz/dep/ooz"
