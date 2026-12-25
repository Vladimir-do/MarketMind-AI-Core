#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${MARKETMIND_PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python3"
fi

# Let app.config resolve .env, environment overrides and one runtime root.
export MARKETMIND_MODE=work
export OZON_SKIP_BROWSER_AFTER_API_BLOCK="${OZON_SKIP_BROWSER_AFTER_API_BLOCK:-1}"

RUNTIME_DIR="$("$PYTHON_BIN" -c 'from app.config import RUNTIME_DATA_DIR; print(RUNTIME_DATA_DIR)')"
"$PYTHON_BIN" -m app.runtime_cli init
if ! "$PYTHON_BIN" -m app.runtime_cli backup-if-needed; then
  echo "Не удалось создать резервную копию. MarketMind не запущен." >&2
  exit 1
fi
if ! "$PYTHON_BIN" -m app.runtime_cli db-upgrade; then
  echo "Не удалось обновить схему базы данных. MarketMind не запущен." >&2
  exit 1
fi

pause() {
  echo
  read -r -p "Нажми Enter, чтобы вернуться в меню..."
}

run_planned() { bash "$ROOT_DIR/scripts/planned_marketmind_run.sh"; }

run_web() {
  local port="${MARKETMIND_WEB_PORT:-8000}"
  echo "Веб-интерфейс: http://127.0.0.1:$port"
  echo "Остановка: Ctrl+C"
  "$PYTHON_BIN" -m app.main --web --host 127.0.0.1 --port "$port"
}

run_telegram() {
  echo "Запуск Telegram-бота (нужен BOT_TOKEN в .env)."
  echo "Остановка: Ctrl+C"
  "$PYTHON_BIN" -m app.main --telegram
}

run_metrics() { "$PYTHON_BIN" -m app.main --metrics "${MARKETMIND_METRICS_LIMIT:-20}"; }
run_blocks() { "$PYTHON_BIN" -m app.main --blocks "${MARKETMIND_BLOCKS_LIMIT:-20}"; }
run_ozon_login() { "$PYTHON_BIN" -m app.main --ozon-login; }

# Non-interactive startup is useful for service managers and release smoke tests.
if [[ "${1:-}" == "--web" && $# == 1 ]]; then
  port="${MARKETMIND_WEB_PORT:-8000}"
  exec "$PYTHON_BIN" -m app.main --web --host 127.0.0.1 --port "$port"
elif [[ $# != 0 ]]; then
  echo "Usage: bash start_marketmind.sh [--web]" >&2
  exit 2
fi

while true; do
  if [[ -t 1 && -n "${TERM:-}" ]]; then clear; fi
  cat <<MENU
MarketMind AI Launcher

Проект: $ROOT_DIR
Python: $PYTHON_BIN
Runtime: $RUNTIME_DIR

1. Плановый запуск: обновление + отчёт + диагностика
2. Открыть веб-интерфейс
3. Показать последние метрики парсинга
4. Показать последние блокировки
5. Ozon login / сохранить браузерный профиль
6. Запустить Telegram-бота
0. Выход
MENU
  read -r -p "Выбери пункт: " choice || exit 0
  echo
  case "$choice" in
    1) run_planned; pause ;;
    2) run_web || echo "Веб-интерфейс завершился с ошибкой." >&2; pause ;;
    3) run_metrics; pause ;;
    4) run_blocks; pause ;;
    5) run_ozon_login; pause ;;
    6) run_telegram; pause ;;
    0) exit 0 ;;
    *) echo "Неизвестный пункт: $choice"; pause ;;
  esac
done
