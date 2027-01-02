#!/usr/bin/env bash
# Reproducible Blood 0.0.30 toolchain for this machine: no root, no system installs.
# Downloads the pinned Blood release, Ubuntu 24.04 Clang 18.1.3/lld, Brotli and
# ImageMagick 6 runtime, pyooz Kraken sources and the rootless Arrow/Parquet SDK,
# then builds codec/tables/Parquet FFI from source via tools/blood/build-ffi.sh
# and writes the wrappers tools/blood/blood and tools/blood/clang.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd -P)
cache="$root/.cache/blood-toolchain"
ffi="$cache/ffi"
blood_version=0.0.30
blood_archive="blood-${blood_version}-linux-x86_64.tar.gz"
blood_url="https://github.com/anomalyco/blood/releases/download/v${blood_version}"

mkdir -p "$cache/debs" "$cache/toolchain" "$ffi/debs" "$ffi/sysroot" "$ffi/ooz" "$root/blood/ffi/lib"

if [[ ! -s "$cache/blood" || ! -d "$cache/std-store" || ! -f "$cache/.blood-$blood_version" ]]; then
    curl -fsSL "$blood_url/$blood_archive" -o "$cache/$blood_archive"
    curl -fsSL "$blood_url/SHA256SUMS.txt" -o "$cache/SHA256SUMS.txt"
    (cd "$cache" && grep "  $blood_archive\$" SHA256SUMS.txt | sha256sum -c -)
    tar -xzf "$cache/$blood_archive" -C "$cache"
    touch "$cache/.blood-$blood_version"
fi

if [[ ! -x "$cache/toolchain/usr/lib/llvm-18/bin/clang" ]]; then
    mkdir -p "$cache/apt/lists/partial" "$cache/apt/cache/archives/partial"
    apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" update >/dev/null
    (cd "$cache/debs" && apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" download \
        clang-18 lld-18 libllvm18 libclang-cpp18 libclang1-18 libclang-common-18-dev >/dev/null)
    for deb in "$cache"/debs/*.deb; do dpkg-deb -x "$deb" "$cache/toolchain"; done
fi

# Development headers and runtime libraries for Blood FFI and bundled codecs.
if [[ ! -f "$ffi/sysroot/usr/include/brotli/decode.h" || ! -e "$ffi/sysroot/usr/lib/x86_64-linux-gnu/libMagickWand-6.Q16.so.7" || ! -f "$ffi/sysroot/usr/include/unicode/ustring.h" || ! -f "$ffi/sysroot/usr/include/pcre2.h" ]]; then
    mkdir -p "$cache/apt/lists/partial" "$cache/apt/cache/archives/partial"
    apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" update >/dev/null 2>&1 || true
    (cd "$ffi/debs" && apt-get -o "Dir::State::lists=$cache/apt/lists" -o "Dir::Cache=$cache/apt/cache" download \
        libbrotli-dev libmagickwand-6.q16-7t64 libmagickcore-6.q16-7t64 libmagickcore-6.q16-7-extra imagemagick-6-common \
        libicu-dev libevent-dev libcurl4-openssl-dev libssl-dev libpcre2-dev >/dev/null)
    for deb in "$ffi"/debs/*.deb; do dpkg-deb -x "$deb" "$ffi/sysroot"; done
    # Runtime libraries live in the system /lib; point broken -dev symlinks there.
    for d in "$ffi/sysroot/usr/lib/x86_64-linux-gnu" "$ffi/sysroot/lib/x86_64-linux-gnu"; do
        [ -d "$d" ] || continue
        for l in "$d"/*; do
            [ -L "$l" ] || continue
            t=$(readlink "$l"); [ -e "$l" ] && continue
            if [ -e "/lib/x86_64-linux-gnu/$t" ]; then ln -sfn "/lib/x86_64-linux-gnu/$t" "$l"
            elif [ -e "/usr/lib/x86_64-linux-gnu/$t" ]; then ln -sfn "/usr/lib/x86_64-linux-gnu/$t" "$l"; fi
        done
    done
fi

# pyooz 0.0.8 Kraken/LZNA/BitKnit sources for storage/codec.cpp.
if [[ ! -f "$ffi/ooz/ooz/dep/ooz/kraken.cpp" ]]; then
    version=0.0.8
    sha=98916331773493764483bc6448c9c6166bf2440939abe77cd140509038cc3adf
    archive="$ffi/ooz/pyooz-$version.tar.gz"
    curl -qfsSL "https://files.pythonhosted.org/packages/97/95/025dc21dbfe92855d6ab7b3c960159a682f647f71ac748714f0512695af6/pyooz-$version.tar.gz" -o "$archive"
    echo "$sha  $archive" | sha256sum -c -
    tar -xzf "$archive" -C "$ffi/ooz" --strip-components=1 "pyooz-$version/ooz/dep/ooz"
fi

# Apache Arrow/Parquet 16.1.0 (noble) and runtime dependencies for real
# Parquet export. Everything is unpacked under .cache/blood-ffi/arrow.
arrow="$root/.cache/blood-ffi/arrow"
arrow_sys="$arrow/sysroot"
if [[ ! -f "$arrow_sys/usr/include/arrow/api.h" || ! -e "$arrow_sys/usr/lib/x86_64-linux-gnu/libarrow.so.1601" ]]; then
    mkdir -p "$arrow/debs" "$arrow/udebs" "$arrow_sys"
    for p in libarrow-dev_16.1.0-1_amd64.deb libarrow1600_16.1.0-1_amd64.deb libparquet-dev_16.1.0-1_amd64.deb libparquet1600_16.1.0-1_amd64.deb; do
        [ -f "$arrow/debs/$p" ] || curl -qfsSL "https://apache.jfrog.io/artifactory/arrow/ubuntu/pool/noble/main/a/apache-arrow/$p" -o "$arrow/debs/$p"
        dpkg-deb -x "$arrow/debs/$p" "$arrow_sys"
    done
    L="$arrow/apt/lists"; C="$arrow/apt/cache"
    mkdir -p "$L/partial" "$C/archives/partial"
    apt-get -o "Dir::State::lists=$L" -o "Dir::Cache=$C" update >/dev/null 2>&1 || true
    for p in libthrift-0.19.0t64 libre2-10 libutf8proc3 libabsl20220623t64 libprotobuf32t64 libsnappy1v5 libcares2 libgrpc++1.51t64 libgrpc29t64; do
        (cd "$arrow/udebs" && apt-get -o "Dir::State::lists=$L" -o "Dir::Cache=$C" download "$p" >/dev/null 2>&1 || true)
    done
    for deb in "$arrow"/udebs/*.deb; do [ -f "$deb" ] && dpkg-deb -x "$deb" "$arrow_sys"; done
fi

# Build codec/tables/Parquet plugin from source (idempotent; rebuilds stale outputs)
# and compile-check the DDS/texture C sources. Set BLOOD_FFI_FORCE=1 to rebuild all.
ffi_args=()
[[ "${BLOOD_FFI_FORCE:-0}" == 1 ]] && ffi_args+=(--force)
"$root/tools/blood/build-ffi.sh" "${ffi_args[@]}"

mkdir -p "$root/tools/blood"
cat > "$root/tools/blood/clang" <<'EOF'
#!/bin/sh
# Clang 18.1.3 unpacked under .cache/blood-toolchain, with its shared libraries
# and the unpacked development headers/libraries for pcre2, brotli and Magick.
root=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd -P)
d="$root/.cache/blood-toolchain/toolchain"
s="$root/.cache/blood-toolchain/ffi/sysroot"
a="$root/.cache/blood-ffi/arrow/sysroot"
export CPATH="$s/usr/include:$s/usr/include/x86_64-linux-gnu:$a/usr/include${CPATH:+:$CPATH}"
export C_INCLUDE_PATH="$CPATH"
export LIBRARY_PATH="$s/usr/lib/x86_64-linux-gnu:$a/usr/lib/x86_64-linux-gnu${LIBRARY_PATH:+:$LIBRARY_PATH}"
export LD_LIBRARY_PATH="$d/usr/lib/x86_64-linux-gnu:$s/usr/lib/x86_64-linux-gnu:$a/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$d/usr/lib/llvm-18/bin/clang" "$@"
EOF
cat > "$root/tools/blood/blood" <<'EOF'
#!/bin/sh
# Run pinned Blood 0.0.30 with the workspace Clang wrapper and unpacked FFI libs.
root=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd -P)
d="$root/.cache/blood-toolchain"
export BLOOD_CC="$root/tools/blood/clang"
s="$root/.cache/blood-toolchain/ffi/sysroot"
a="$root/.cache/blood-ffi/arrow/sysroot"
export CPATH="$s/usr/include:$s/usr/include/x86_64-linux-gnu:$a/usr/include${CPATH:+:$CPATH}"
export LIBRARY_PATH="$s/usr/lib/x86_64-linux-gnu:$a/usr/lib/x86_64-linux-gnu${LIBRARY_PATH:+:$LIBRARY_PATH}"
export LD_LIBRARY_PATH="$s/usr/lib/x86_64-linux-gnu:$a/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PYPOE_PARQUET_PLUGIN="$root/blood/ffi/lib/pypoe_parquet.so"
export MAGICK_HOME="$s/usr"
export MAGICK_CONFIGURE_PATH="$s/etc/ImageMagick-6"
export MAGICK_CODER_MODULE_PATH="$s/usr/lib/x86_64-linux-gnu/ImageMagick-6.9.12/modules-Q16/coders"
export PATH="$d:$PATH"
exec "$d/blood" "$@"
EOF
chmod +x "$root/tools/blood/clang" "$root/tools/blood/blood"
"$root/tools/blood/blood" --version
"$root/tools/blood/clang" --version | head -1
