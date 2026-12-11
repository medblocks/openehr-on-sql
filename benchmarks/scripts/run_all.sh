#!/usr/bin/env bash
# End-to-end reproducible benchmark runner.
# Runs targets SEQUENTIALLY so no two systems compete for host CPU or disk I/O during measurement.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH_DIR="$(cd "$HERE/.." && pwd)"
REPO_DIR="$(cd "$BENCH_DIR/.." && pwd)"

export BENCH_SCALE="${BENCH_SCALE:-smoke}"
export BENCH_RESULTS_DIR="${BENCH_RESULTS_DIR:-$BENCH_DIR/results/$BENCH_SCALE}"
export BENCH_VUS="${BENCH_VUS:-20}"
export BENCH_DURATION="${BENCH_DURATION:-30s}"
export BENCH_WARMUP="${BENCH_WARMUP:-10s}"
export BENCH_OLAP_VUS="${BENCH_OLAP_VUS:-4}"
export BENCH_OLAP_ITERS="${BENCH_OLAP_ITERS:-10}"
BENCH_FRESH="${BENCH_FRESH:-1}"

mkdir -p "$BENCH_RESULTS_DIR"

TARGETS="${BENCH_TARGETS:-ehrbase ferroehr api-rust api-go api-node api-python api-java api-dotnet}"
WORKLOADS="${BENCH_WORKLOADS:-oltp_read olap_queries oltp_mixed oltp_write}"

if [ "$BENCH_FRESH" = "1" ]; then
  echo "==> Resetting containers and volumes for a clean $BENCH_SCALE run..."
  docker compose -f "$BENCH_DIR/docker-compose.yml" down -v >/dev/null 2>&1 || true
  if [[ " $TARGETS " == *" ferroehr "* ]]; then
    "$BENCH_DIR/ferroehr.sh" down >/dev/null 2>&1 || true
  fi
fi

echo "==> Starting benchmark stack (scale=$BENCH_SCALE, VUs=$BENCH_VUS, duration=$BENCH_DURATION, results=$BENCH_RESULTS_DIR)"
docker compose -f "$BENCH_DIR/docker-compose.yml" up -d --build
if [[ " $TARGETS " == *" ferroehr "* ]]; then
  "$BENCH_DIR/ferroehr.sh" up
fi

echo "==> Waiting for services..."
wait_url() {
  local name="$1" url="$2"
  printf "  waiting for %-12s" "$name"
  until curl -sf -o /dev/null "$url"; do printf .; sleep 2; done
  echo " ok"
}

[[ " $TARGETS " == *" ehrbase "* ]]    && wait_url ehrbase    "http://127.0.0.1:8081/ehrbase/rest/openehr/v1/definition/template/adl1.4"
[[ " $TARGETS " == *" ferroehr "* ]]   && wait_url ferroehr   "http://ferroehr:ferroehr@127.0.0.1:8080/ferroehr/rest/openehr/v1/definition/template/adl1.4"
[[ " $TARGETS " == *" api-rust "* ]]   && wait_url api-rust   "http://127.0.0.1:8101/health"
[[ " $TARGETS " == *" api-go "* ]]     && wait_url api-go     "http://127.0.0.1:8102/health"
[[ " $TARGETS " == *" api-node "* ]]   && wait_url api-node   "http://127.0.0.1:8103/health"
[[ " $TARGETS " == *" api-python "* ]] && wait_url api-python "http://127.0.0.1:8104/health"
[[ " $TARGETS " == *" api-java "* ]]   && wait_url api-java   "http://127.0.0.1:8105/health"
[[ " $TARGETS " == *" api-dotnet "* ]] && wait_url api-dotnet "http://127.0.0.1:8106/health"

SEED_TARGETS="postgres"
[[ " $TARGETS " == *" ehrbase "* ]]  && SEED_TARGETS="$SEED_TARGETS,ehrbase"
[[ " $TARGETS " == *" ferroehr "* ]] && SEED_TARGETS="$SEED_TARGETS,ferroehr"

echo "==> Seeding identical dataset ($BENCH_SCALE) to: $SEED_TARGETS"
uv run --project "$REPO_DIR" python "$HERE/seed.py" --scale "$BENCH_SCALE" --targets "$SEED_TARGETS"

echo "==> Verifying query parity across targets (logging any server 408 timeouts)..."
uv run --project "$REPO_DIR" python "$HERE/verify.py" --targets "$SEED_TARGETS" || echo "WARN: verify.py reported a timeout/mismatch (continuing benchmark)"

echo "==> Recording PostgreSQL disk footprint..."
uv run --project "$REPO_DIR" python "$HERE/storage_report.py"

for workload in $WORKLOADS; do
  for target in $TARGETS; do
    # Reset sql-db back to the clean seeded state before each SQL API write/mixed run
    # so all 4 languages write against the exact same table & index size.
    if [[ ("$workload" == "oltp_write" || "$workload" == "oltp_mixed") && "$target" == api-* ]]; then
      echo "==> Resetting sql-db to clean $BENCH_SCALE baseline before $workload ($target)..."
      uv run --project "$REPO_DIR" python "$HERE/seed.py" --scale "$BENCH_SCALE" --targets postgres >/dev/null
    fi

    echo "==> Running k6: workload=$workload target=$target"
    TARGET="$target" \
    EHR_IDS_FILE="$BENCH_RESULTS_DIR/ehr_ids.json" \
    QUERIES_FILE="$BENCH_DIR/queries/queries.json" \
    K6_WEB_DASHBOARD=true \
    K6_WEB_DASHBOARD_OPEN=false \
    K6_WEB_DASHBOARD_EXPORT="$BENCH_RESULTS_DIR/k6_${workload}_${target}.html" \
    k6 run --quiet \
      --summary-trend-stats="min,med,avg,p(90),p(95),p(99),max" \
      --summary-export="$BENCH_RESULTS_DIR/${workload}_${target}.summary.json" \
      "$BENCH_DIR/k6/${workload}.js" || true
  done
done

echo "==> Generating Markdown & HTML reports..."
uv run --project "$REPO_DIR" python "$HERE/report.py"
