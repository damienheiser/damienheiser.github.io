#!/usr/bin/env bash
# Rebuild the checked-in web module with clang, wasm-ld, and a WASI sysroot.
# WASI_SYSROOT=/path/to/wasi-sysroot ./scripts/build-nocturne.sh
set -euo pipefail

project_dir=$(cd "$(dirname "$0")/.." && pwd)
revision=11319d3274b3a1a529a75c243d190b841bcd0028 # Nocturne-v2.0.0
build_dir=$(mktemp -d)
trap 'rm -rf "$build_dir"' EXIT

if [[ -n "${NOCTURNE_SRC:-}" ]]; then
    sdk=$NOCTURNE_SRC
else
    sdk=$build_dir/sdk
    mkdir "$sdk"
    curl --fail --silent --show-error --location \
        "https://codeload.github.com/arf-io/nocturne-sdk/tar.gz/$revision" |
        tar -xz -C "$sdk" --strip-components=1
fi

: "${WASI_SYSROOT:?Set WASI_SYSROOT to the WASI SDK sysroot directory}"
output=$build_dir/nocturne-ink.wasm
"${CC:-clang}" --target=wasm32-wasip1 --sysroot="$WASI_SYSROOT" \
    -std=c99 -Oz -flto -ffp-contract=off -fvisibility=hidden \
    -I"$sdk/include" -nostartfiles -Wl,--no-entry -Wl,--strip-all \
    -Wl,--export=afterhours_star -Wl,--export=afterhours_ink \
    "$project_dir/scripts/nocturne-ink.c" "$sdk/src/color.c" "$sdk/src/twinkle.c" \
    "$sdk/src/fdlibm/"*.c -lc -nostdlib -o "$output"

install -m 644 "$output" "$project_dir/assets/vendor/nocturne-ink.wasm"
install -m 644 "$sdk/LICENSE" "$project_dir/assets/vendor/Nocturne-LICENSE.txt"
install -m 644 "$sdk/src/fdlibm/NOTICE" "$project_dir/assets/vendor/Nocturne-fdlibm-NOTICE.txt"
