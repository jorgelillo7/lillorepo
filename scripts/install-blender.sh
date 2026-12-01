#!/usr/bin/env bash
# Installs a pinned Blender into /Applications from blender.org, for headless 3D work
# (`/Applications/Blender.app/Contents/MacOS/Blender -b -P script.py`): the designer role.
#
# The image must match the pinned SHA-256 and the app must carry the Blender Foundation's
# Developer ID signature, or nothing is installed. To move to a new release, change VERSION,
# run with --print-sha to read the new image's checksum, and pin it.
#
# Usage: bash scripts/install-blender.sh [--print-sha]
set -euo pipefail

VERSION="5.3.0"
SHA256="2d802b54766741e612cead50b03ebbc8eb64dadc71eda932573d256b8a784720"
SERIES="${VERSION%.*}"
URL="https://download.blender.org/release/Blender${SERIES}/blender-${VERSION}-macos-arm64.dmg"
APP="/Applications/Blender.app"

if [[ "$(uname -m)" != "arm64" ]]; then
  echo "This script pins the Apple Silicon build only." >&2
  exit 1
fi

if [[ "${1:-}" != "--print-sha" && -x "${APP}/Contents/MacOS/Blender" ]] &&
  "${APP}/Contents/MacOS/Blender" --version 2>/dev/null | head -1 | grep -q "Blender ${VERSION}"; then
  echo "Blender ${VERSION} is already installed."
  exit 0
fi

work="$(mktemp -d)"
mount="${work}/mount"
trap 'hdiutil detach -quiet "${mount}" 2>/dev/null || true; rm -rf "${work}"' EXIT

echo "Downloading ${URL}"
curl -fL --proto '=https' -o "${work}/blender.dmg" "${URL}"
got="$(shasum -a 256 "${work}/blender.dmg" | cut -d' ' -f1)"
if [[ "${1:-}" == "--print-sha" ]]; then
  echo "${got}"
  exit 0
fi
if [[ "${got}" != "${SHA256}" ]]; then
  echo "Checksum mismatch: expected ${SHA256}, got ${got}" >&2
  exit 1
fi

mkdir -p "${mount}"
hdiutil attach -quiet -nobrowse -readonly -mountpoint "${mount}" "${work}/blender.dmg"
codesign --verify --deep --strict "${mount}/Blender.app"
signer="$(codesign -dvv "${mount}/Blender.app" 2>&1)"
if [[ "${signer}" != *"Authority=Developer ID Application: Stichting Blender Foundation (68UA947AUU)"* ]]; then
  echo "Blender.app is not signed by the Blender Foundation." >&2
  exit 1
fi

rm -rf "${APP}"
ditto "${mount}/Blender.app" "${APP}"
"${APP}/Contents/MacOS/Blender" --version | head -1
