#!/bin/sh
# Start (or stop, with "down") FerroEHR from the docker-compose.yml attached to its release.
# The file is BUSL-1.1, so it is downloaded and checked here, not copied into this repository.
set -eu
VERSION=v5.7.0
SHA256=489a457aa7779d0471b2d4754b743867f666e81d480d78db53ebdfd522a9f9a2
DIR="$(cd "$(dirname "$0")" && pwd)/.ferroehr"
FILE="$DIR/docker-compose.yml"
mkdir -p "$DIR"
if [ ! -f "$FILE" ]; then
  curl -fsSL -o "$FILE" "https://github.com/FerroHEALTH/FerroEHR/releases/download/$VERSION/docker-compose.yml"
fi
echo "$SHA256  $FILE" | shasum -a 256 -c - >/dev/null
# The local EHR index stores EHR_STATUS.subject as the export sends it. The usage report is off.
export FERROEHR_EHR_INDEX=local FERROEHR__USAGE_REPORT__ENABLED=false
if [ "${1:-up}" = "down" ]; then
  docker compose -p ferroehr -f "$FILE" down -v
else
  docker compose -p ferroehr -f "$FILE" up -d --wait
fi
