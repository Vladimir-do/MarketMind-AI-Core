#!/usr/bin/env bash
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${MARKETMIND_PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python3"
fi

# Resolve the same runtime location as the application, including .env.
export MARKETMIND_MODE=work
export OZON_SKIP_BROWSER_AFTER_API_BLOCK="${OZON_SKIP_BROWSER_AFTER_API_BLOCK:-1}"
if ! RUNTIME_DIR="$("$PYTHON_BIN" -c 'from app.config import RUNTIME_DATA_DIR; print(RUNTIME_DATA_DIR)')"; then
  echo "Could not resolve runtime directory." >&2
  exit 1
fi

LOG_DIR="${MARKETMIND_SCHEDULE_LOG_DIR:-$RUNTIME_DIR/logs/scheduled}"
mkdir -p "$LOG_DIR" || exit 1

STAMP="$(date +%Y%m%d_%H%M%S)"
RUN_LOG="$LOG_DIR/planned_run_$STAMP.log"
FAILED_STAGES=()

run_stage() {
  local title="$1"
  shift
  echo "== $title =="
  if "$@"; then
    echo "STATUS: OK"
  else
    local code=$?
    echo "STATUS: FAILED (exit=$code)"
    FAILED_STAGES+=("$title:$code")
    echo
    return "$code"
  fi
  echo
}

run_all() {
  echo "MarketMind planned run started: $(date -Is)"
  echo "Root: $ROOT_DIR"
  echo "Python: $PYTHON_BIN"
  echo "Runtime: $RUNTIME_DIR"
  echo

  if run_stage "Backup" "$PYTHON_BIN" -m app.runtime_cli backup-if-needed &&
    run_stage "Database migration" "$PYTHON_BIN" -m app.runtime_cli db-upgrade; then
    run_stage "Update products" "$PYTHON_BIN" -m app.main --update || true
    run_stage "Generate report" "$PYTHON_BIN" -m app.main --report || true
    run_stage "Recent metrics" "$PYTHON_BIN" -m app.main --metrics 20 || true
    run_stage "Recent blocks" "$PYTHON_BIN" -m app.main --blocks 20 || true
  else
    echo "Backup or database migration failed; update skipped."
  fi

  echo "MarketMind planned run finished: $(date -Is)"
  if ((${#FAILED_STAGES[@]})); then
    echo "RESULT: FAILED"
    printf 'Failed stage: %s\n' "${FAILED_STAGES[@]}"
    return 1
  fi
  echo "RESULT: OK"
}

# The producer runs in a subshell. Check the pipeline status, not its array
# in the parent shell; pipefail also makes log write failures visible.
if ! run_all 2>&1 | tee "$RUN_LOG"; then
  echo "Run completed with errors. Log: $RUN_LOG"
  exit 1
fi

echo "Run completed successfully. Log: $RUN_LOG"
