@echo off
setlocal

cd /d "%~dp0"

rem Prefer the project venv. Otherwise support the Windows Python Launcher
rem (py -3 selects the newest installed Python 3) before falling back to PATH.
set "PYTHON_ARGS="
if exist ".venv\Scripts\python.exe" (
  set "PYTHON=.venv\Scripts\python.exe"
) else if exist ".venv\bin\python" (
  set "PYTHON=.venv\bin\python"
) else if exist "%SystemRoot%\py.exe" (
  set "PYTHON=%SystemRoot%\py.exe"
  set "PYTHON_ARGS=-3"
) else if exist "%LocalAppData%\Programs\Python\Launcher\py.exe" (
  set "PYTHON=%LocalAppData%\Programs\Python\Launcher\py.exe"
  set "PYTHON_ARGS=-3"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python 3.11 or 3.12 was not found. Install Python and rerun this launcher.
    exit /b 1
  )
  set "PYTHON=python"
)

if not defined MARKETMIND_HOME set "MARKETMIND_HOME=%CD%\runtime"
set "MARKETMIND_MODE=work"
if not defined MARKETMIND_DATA_DIR set "MARKETMIND_DATA_DIR=%MARKETMIND_HOME%"
if not defined MARKETMIND_WORKSPACE_DIR set "MARKETMIND_WORKSPACE_DIR=%MARKETMIND_HOME%\projects"
if not defined DATABASE_URL set "DATABASE_URL=sqlite+aiosqlite:///%MARKETMIND_HOME:\=/%/database/marketmind.db"
if not defined LOG_FILE set "LOG_FILE=%MARKETMIND_HOME%\logs\marketmind.log"
if not defined SCRAPE_ATTEMPTS_JSONL set "SCRAPE_ATTEMPTS_JSONL=%MARKETMIND_HOME%\logs\scrape_attempts.jsonl"
if not defined BLOCK_PATTERNS_JSONL set "BLOCK_PATTERNS_JSONL=%MARKETMIND_HOME%\logs\blocked_patterns.jsonl"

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
"%PYTHON%" %PYTHON_ARGS% -m app.runtime_cli backup-if-needed
if errorlevel 1 (
  echo Не удалось создать резервную копию. Веб-интерфейс не запущен.
  exit /b 1
)
echo Откройте: http://127.0.0.1:%MARKETMIND_WEB_PORT%/projects
echo Для безопасной остановки нажмите Ctrl+C в этом окне.

"%PYTHON%" %PYTHON_ARGS% -m app.main --web --host 127.0.0.1 --port "%MARKETMIND_WEB_PORT%"
