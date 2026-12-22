@echo off
setlocal

cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
  set "PYTHON=.venv\Scripts\python.exe"
) else if exist ".venv\bin\python" (
  set "PYTHON=.venv\bin\python"
) else (
  set "PYTHON=python"
)

if "%MARKETMIND_HOME%"=="" set "MARKETMIND_HOME=%CD%\runtime"
set "MARKETMIND_MODE=work"
set "MARKETMIND_DATA_DIR=%MARKETMIND_HOME%"
set "MARKETMIND_WORKSPACE_DIR=%MARKETMIND_HOME%\projects"
set "DATABASE_URL=sqlite+aiosqlite:///%MARKETMIND_HOME:\=/%/database/marketmind.db"
set "LOG_FILE=%MARKETMIND_HOME%\logs\marketmind.log"
set "SCRAPE_ATTEMPTS_JSONL=%MARKETMIND_HOME%\logs\scrape_attempts.jsonl"
set "BLOCK_PATTERNS_JSONL=%MARKETMIND_HOME%\logs\blocked_patterns.jsonl"

rem MCP is optional; configure it explicitly via .env or environment.
if "%MARKETMIND_WEB_PORT%"=="" set "MARKETMIND_WEB_PORT=18080"

mkdir "%MARKETMIND_HOME%\database" 2>nul
mkdir "%MARKETMIND_HOME%\projects" 2>nul
mkdir "%MARKETMIND_HOME%\uploads" 2>nul
mkdir "%MARKETMIND_HOME%\exports" 2>nul
mkdir "%MARKETMIND_HOME%\reports" 2>nul
mkdir "%MARKETMIND_HOME%\backups" 2>nul
mkdir "%MARKETMIND_HOME%\logs" 2>nul

echo РАБОЧИЙ РЕЖИМ. ДАННЫЕ СОХРАНЯЮТСЯ
echo MARKETMIND_HOME=%MARKETMIND_HOME%
echo MCP сервер: опционально, настройка в .env
"%PYTHON%" -m app.runtime_cli backup-if-needed
if errorlevel 1 (
  echo Не удалось создать резервную копию. Веб-интерфейс не запущен.
  exit /b 1
)
echo Откройте: http://127.0.0.1:%MARKETMIND_WEB_PORT%/projects
echo Для безопасной остановки нажмите Ctrl+C в этом окне.

"%PYTHON%" -m app.main --web --host 127.0.0.1 --port "%MARKETMIND_WEB_PORT%"
