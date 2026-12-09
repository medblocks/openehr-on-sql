#!/bin/sh
# Start every service of the full test run, then print the variables that turn on its tests.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
docker compose -f "$HERE/docker-compose.yml" up -d
"$HERE/ferroehr.sh" up
printf 'waiting for EHRbase'
until curl -sf -o /dev/null http://localhost:8081/ehrbase/rest/openehr/v1/definition/template/adl1.4; do printf .; sleep 3; done
echo
cat <<VARS
export OPENEHR_ON_SQL_TEST_POSTGRES=postgresql://lake:lake@localhost:55432/lake
export EHRBASE_URL=http://localhost:8081/ehrbase/rest/openehr/v1
export FERROEHR_URL=http://ferroehr:ferroehr@localhost:8080/ferroehr/rest/openehr/v1
VARS
