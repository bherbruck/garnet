#!/usr/bin/env bash
# Compile the freestanding display interpreter. No WASI or C runtime.
set -eu
cd "$(dirname "$0")"
if command -v wasm-ld >/dev/null; then
    link=(wasm-ld)
else
    link=("$(rustc --print sysroot)/lib/rustlib/$(rustc -vV | sed -n 's/^host: //p')/bin/rust-lld" -flavor wasm)
fi
obj=$(mktemp)
trap 'rm -f "$obj"' EXIT
clang --target=wasm32 -O3 -ffreestanding -fno-honor-nans -fno-signed-zeros -fno-math-errno -nostdlib -c view.c -o "$obj"
"${link[@]}" --no-entry --strip-all --export-memory -z stack-size=262144 --allow-undefined \
    --export=zbuffer --export=peel --export=input --export=output --export=setup --export=probe --export=begin --export=draw \
    "$obj" -o view.wasm
