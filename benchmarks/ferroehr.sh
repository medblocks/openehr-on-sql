#!/usr/bin/env bash
# Start (or stop, with "down") FerroEHR with the same CPU/RAM limits as the rest of the benchmark.
set -euo pipefail
VERSION=v5.7.0
SHA256=489a457aa7779d0471b2d4754b743867f666e81d480d78db53ebdfd522a9f9a2
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="$HERE/.ferroehr"
FILE="$DIR/docker-compose.yml"
mkdir -p "$DIR"
if [ ! -f "$FILE" ]; then
  curl -fsSL -o "$FILE" "https://github.com/FerroHEALTH/FerroEHR/releases/download/$VERSION/docker-compose.yml"
fi
echo "$SHA256  $FILE" | shasum -a 256 -c - >/dev/null

export FERROEHR_EHR_INDEX=local
export FERROEHR__USAGE_REPORT__ENABLED=false

if [ "${1:-up}" = "down" ]; then
  docker compose -p openehr-bench-ferroehr -f "$FILE" -f "$HERE/ferroehr.override.yml" down -v
else
  docker compose -p openehr-bench-ferroehr -f "$FILE" -f "$HERE/ferroehr.override.yml" up -d --wait
fi
