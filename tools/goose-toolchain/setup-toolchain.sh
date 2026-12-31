#!/usr/bin/env bash
# Reproducible Goose v2026.6 comparison toolchain without root.
# Downloads the prebuilt Goose compiler, Ubuntu 24.04 development packages
# (ICU, libevent, libcurl, OpenSSL, PCRE2, Brotli) and the pyooz Kraken sources
# into .cache/goose-toolchain/, then writes tools/goose-toolchain/goose and tools/goose-toolchain/cc.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd -P)
cache="$root/.cache/goose-toolchain"
goose_ref=${GOOSE_VERSION:-v2026.6}
release="goose-${goose_ref}-linux-x64"
goose_url="https://github.com/aardappel/goose/releases/download/${goose_ref}"

mkdir -p "$cache/debs" "$cache/sysroot" "$cache/ooz"

if [[ ! -d "$cache/$release" ]]; then
    archive="$cache/$release.tar.gz"
    curl -qfsSL "$goose_url/$release.tar.gz" -o "$archive"
    if [[ "$goose_ref" == "v2026.6" ]]; then
        echo "76a4b32b72f8af6e2dbe117a7bcb39318a95781c1f0292e27bc946a83702640b  $archive" | sha256sum -c -
    fi
    tar -xzf "$archive" -C "$cache"
fi

# Ubuntu noble development packages, unpacked into a private sysroot.
if [[ ! -f "$cache/sysroot/usr/include/unicode/ustring.h" ]]; then
    mkdir -p "$cache/apt/lists/partial" "$cache/apt/cache/archives/partial"
    apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" update >/dev/null
    (cd "$cache/debs" && apt-get -o "Dir::State::lists=$cache/apt/lists" \
        -o "Dir::Cache=$cache/apt/cache" download \
        libicu-dev libevent-dev libcurl4-openssl-dev libssl-dev libpcre2-dev libbrotli-dev >/dev/null)
    for deb in "$cache"/debs/*.deb; do dpkg-deb -x "$deb" "$cache/sysroot"; done
    # Runtime libraries live in the system /lib; point broken -dev symlinks there.
    for d in "$cache/sysroot/usr/lib/x86_64-linux-gnu" "$cache/sysroot/lib/x86_64-linux-gnu"; do
        [ -d "$d" ] || continue
        for l in "$d"/*; do
            [ -L "$l" ] || continue
            t=$(readlink "$l"); [ -e "$l" ] && continue
            if [ -e "/lib/x86_64-linux-gnu/$t" ]; then ln -sfn "/lib/x86_64-linux-gnu/$t" "$l"
            elif [ -e "/usr/lib/x86_64-linux-gnu/$t" ]; then ln -sfn "/usr/lib/x86_64-linux-gnu/$t" "$l"; fi
        done
    done
fi

# pyooz Kraken/LZNA/BitKnit sources for storage/codec.cpp (matches Makefile prepare).
if [[ ! -d "$cache/ooz/ooz/dep/ooz" ]]; then
    version=0.0.8
    sha=98916331773493764483bc6448c9c6166bf2440939abe77cd140509038cc3adf
    archive="$cache/ooz/pyooz-$version.tar.gz"
    curl -qfsSL "https://files.pythonhosted.org/packages/97/95/025dc21dbfe92855d6ab7b3c960159a682f647f71ac748714f0512695af6/pyooz-$version.tar.gz" -o "$archive"
    echo "$sha  $archive" | sha256sum -c -
    tar -xzf "$archive" -C "$cache/ooz" --strip-components=1 "pyooz-$version/ooz/dep/ooz"
fi

mkdir -p "$root/tools/goose-toolchain"
cat > "$root/tools/goose-toolchain/cc" <<EOF
#!/bin/sh
# gcc with the unpacked development headers and libraries.
s="$cache/sysroot"
export CPATH="\$s/usr/include:\$s/usr/include/x86_64-linux-gnu\${CPATH:+:\$CPATH}"
export C_INCLUDE_PATH="\$s/usr/include:\$s/usr/include/x86_64-linux-gnu\${C_INCLUDE_PATH:+:\$C_INCLUDE_PATH}"
export CPLUS_INCLUDE_PATH="\$s/usr/include:\$s/usr/include/x86_64-linux-gnu:\$s/usr/include/c++/13:\$s/usr/include/x86_64-linux-gnu/c++/13\${CPLUS_INCLUDE_PATH:+:\$CPLUS_INCLUDE_PATH}"
export LIBRARY_PATH="\$s/usr/lib/x86_64-linux-gnu:/usr/lib/x86_64-linux-gnu\${LIBRARY_PATH:+:\$LIBRARY_PATH}"
export LD_LIBRARY_PATH="\$s/usr/lib/x86_64-linux-gnu\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
exec /usr/bin/gcc "\$@"
EOF
cat > "$root/tools/goose-toolchain/goose" <<EOF
#!/bin/sh
root="$root"
cache="$cache"
export GOOSE_CC="\$root/tools/goose-toolchain/cc"
export CC="\$root/tools/goose-toolchain/cc"
export CXX="\$root/tools/goose-toolchain/cc"
export CPATH="\$cache/sysroot/usr/include:\$cache/sysroot/usr/include/x86_64-linux-gnu\${CPATH:+:\$CPATH}"
export LIBRARY_PATH="\$cache/sysroot/usr/lib/x86_64-linux-gnu\${LIBRARY_PATH:+:\$LIBRARY_PATH}"
export LD_LIBRARY_PATH="\$cache/sysroot/usr/lib/x86_64-linux-gnu\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
export GOOSE_HOME="\$root/.cache/goose/home"
export TMPDIR="\$root/.cache/goose/tmp"
export XDG_CACHE_HOME="\$root/.cache/goose/xdg"
mkdir -p "\$GOOSE_HOME" "\$TMPDIR" "\$XDG_CACHE_HOME" "\$root/.cache/goose"
if [[ "\${1:-}" == "install-ooz" ]]; then
    rm -rf "\$root/.cache/goose/ooz"
    mkdir -p "\$root/.cache/goose/ooz"
    cp -r "\$cache/ooz/ooz" "\$root/.cache/goose/ooz/ooz"
    exit 0
fi
exec "\$cache/$release/goose" "\$@"
EOF
chmod +x "$root/tools/goose-toolchain/cc" "$root/tools/goose-toolchain/goose"
"$root/tools/goose-toolchain/goose" version
