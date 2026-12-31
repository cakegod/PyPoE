#!/usr/bin/env bash
# Reproducible Blood 0.0.28 toolchain for this machine: no root, no system installs.
# Downloads the pinned Blood release and Ubuntu 24.04 (noble) Clang 18.1.3 + lld
# packages into .cache/blood-toolchain/, unpacks them, and writes the wrappers
# tools/blood/blood and tools/blood/clang.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd -P)
cache="$root/.cache/blood-toolchain"
blood_version=0.0.28
blood_archive="blood-${blood_version}-linux-x86_64.tar.gz"
blood_url="https://github.com/anomalyco/blood/releases/download/v${blood_version}"

mkdir -p "$cache/debs" "$cache/toolchain"

if [[ ! -s "$cache/blood" || ! -d "$cache/std-store" ]]; then
    curl -fsSL "$blood_url/$blood_archive" -o "$cache/$blood_archive"
    curl -fsSL "$blood_url/SHA256SUMS.txt" -o "$cache/SHA256SUMS.txt"
    (cd "$cache" && grep "  $blood_archive\$" SHA256SUMS.txt | sha256sum -c -)
    tar -xzf "$cache/$blood_archive" -C "$cache"
fi

# Ubuntu noble packages. apt-get update runs with a private list/cache directory
# because /var/lib/apt is not writable without root.
if [[ ! -x "$cache/toolchain/usr/lib/llvm-18/bin/clang" ]]; then
    mkdir -p "$cache/apt/lists/partial" "$cache/apt/cache/archives/partial"
    apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" update >/dev/null
    (cd "$cache/debs" && apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" download \
        clang-18 lld-18 libllvm18 libclang-cpp18 libclang1-18 libclang-common-18-dev >/dev/null)
    for deb in "$cache"/debs/*.deb; do dpkg-deb -x "$deb" "$cache/toolchain"; done
fi

mkdir -p "$root/tools/blood"
cat > "$root/tools/blood/clang" <<EOF
#!/bin/sh
# Clang 18.1.3 unpacked under .cache/blood-toolchain, with its shared libraries.
d="$cache/toolchain"
LD_LIBRARY_PATH="\$d/usr/lib/x86_64-linux-gnu\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}" \\
    exec "\$d/usr/lib/llvm-18/bin/clang" "\$@"
EOF
cat > "$root/tools/blood/blood" <<EOF
#!/bin/sh
# Run pinned Blood 0.0.28 with the workspace Clang wrapper.
d="$cache"
export BLOOD_CC="$root/tools/blood/clang"
export PATH="\$d:\$PATH"
exec "\$d/blood" "\$@"
EOF
chmod +x "$root/tools/blood/clang" "$root/tools/blood/blood"
"$root/tools/blood/blood" --version
"$root/tools/blood/clang" --version | head -1
