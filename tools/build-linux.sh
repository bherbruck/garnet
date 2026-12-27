#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(uname -s)-$(uname -m)" != Linux-x86_64 ]]; then
  echo "Use Blood 0.0.24 directly on other targets." >&2
  exit 2
fi
command -v clang >/dev/null
mkdir -p .blood bin
scratch=$(mktemp -d "$PWD/.blood/sdk.XXXXXXXX")
archive="$scratch/sdk.tar.gz"
curl -fsSL --retry 3 https://github.com/anomalyco/blood/releases/download/v0.0.24/blood-0.0.24-linux-x86_64.tar.gz -o "$archive"
echo "e17a873659d8efbc8b772a50fdfda5d4caa34918f03d69b7bbc519028aceda94  $archive" | sha256sum -c -
tar -xzf "$archive" -C "$scratch"
export BLOOD_DB="$(mktemp -d)"
"$scratch/blood" build garnet.main -o bin/garnet-linux-x86_64
