#!/usr/bin/env bash
# One load-test run: prepare data, start the API with a strategy, run Locust, verify.
#
#   loadtest/run.sh <strategy> [users] [scenario]
#   loadtest/run.sh conditional_update 1000 rush
#
# Needs PostgreSQL and Redis reachable through DATABASE_URL / REDIS_URL, migrations
# applied, and `pip install -e ".[dev,loadtest]"`. Run from backend/.
set -euo pipefail

strategy=${1:?strategy: naive | pessimistic_lock | conditional_update | redis_counter}
users=${2:-1000}
scenario=${3:-rush}
games=${LOADTEST_GAMES:-10}
workers=${LOADTEST_API_WORKERS:-3}
port=${LOADTEST_PORT:-8010}
out=loadtest/results/${scenario}-${strategy}-${users}
mkdir -p loadtest/results

export APP_ENV=${APP_ENV:-local} CAPACITY_GUARD=$strategy LOG_LEVEL=WARNING
# Every simulated player applies to every game in the plan, far past the per-player
# application limits (docs/abuse.md), which are not what this run measures.
export JOIN_LIMIT_PER_HOUR=0 JOIN_LIMIT_PER_GAME_PER_DAY=0
export LOADTEST_PLAN=$out.plan.json LOADTEST_SCENARIO=$scenario

python -m loadtest.prepare --users "$users" --games "$games" --plan "$LOADTEST_PLAN"

uvicorn app.main:app --port "$port" --workers "$workers" --log-level warning --no-access-log \
  --timeout-keep-alive 120 &
api=$!
trap 'kill $api 2>/dev/null; wait $api 2>/dev/null || true' EXIT
for _ in $(seq 50); do
  curl -fs "http://127.0.0.1:$port/api/v1/health" >/dev/null && break
  sleep 0.2
done

# Every player starts within the first second; the run ends when all have finished.
locust -f loadtest/locustfile.py --headless --host "http://127.0.0.1:$port" \
  --users "$users" --spawn-rate "$users" --run-time 10m \
  --csv "$out" --only-summary --exit-code-on-error 0

python -m loadtest.verify --plan "$LOADTEST_PLAN" --out "$out.verify.json"
