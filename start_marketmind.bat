@echo off
setlocal

cd /d "%~dp0"

rem Prefer the project venv. Otherwise support the Windows Python Launcher
rem (prefer 3.12, then 3.11) before falling back to PATH.
set "PYTHON_ARGS="
if exist ".venv\Scripts\python.exe" (
  set "PYTHON=.venv\Scripts\python.exe"
) else if exist ".venv\bin\python" (
  set "PYTHON=.venv\bin\python"
) else if exist "%SystemRoot%\py.exe" (
  set "PYTHON=%SystemRoot%\py.exe"
  set "PYTHON_ARGS=-3.12"
) else if exist "%LocalAppData%\Programs\Python\Launcher\py.exe" (
  set "PYTHON=%LocalAppData%\Programs\Python\Launcher\py.exe"
  set "PYTHON_ARGS=-3.12"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python 3.11 or 3.12 was not found. Install Python and rerun this launcher.
    exit /b 1
  )
  set "PYTHON=python"
)

if defined PYTHON_ARGS (
  "%PYTHON%" -3.12 -c "import sys" >nul 2>nul
  if errorlevel 1 set "PYTHON_ARGS=-3.11"
)
"%PYTHON%" %PYTHON_ARGS% -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3, 11), (3, 12)) else 1)" >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 or 3.12 is required. Install a supported version and recreate .venv.
  exit /b 1
)

rem Runtime paths are resolved by app.config using environment and .env.
set "MARKETMIND_MODE=work"

rem MCP is optional; configure it explicitly via .env or environment.
if "%MARKETMIND_WEB_PORT%"=="" set "MARKETMIND_WEB_PORT=18080"

echo РАБОЧИЙ РЕЖИМ. ДАННЫЕ СОХРАНЯЮТСЯ
"%PYTHON%" %PYTHON_ARGS% -m app.runtime_cli init
if errorlevel 1 (
  echo Не удалось подготовить каталог данных. Веб-интерфейс не запущен.
  exit /b 1
)
echo MCP сервер: опционально, настройка в .env
"%PYTHON%" %PYTHON_ARGS% -m app.runtime_cli backup-if-needed
if errorlevel 1 (
  echo Не удалось создать резервную копию. Веб-интерфейс не запущен.
  exit /b 1
)
"%PYTHON%" %PYTHON_ARGS% -m app.runtime_cli db-upgrade
if errorlevel 1 (
  echo Не удалось обновить схему базы данных. Веб-интерфейс не запущен.
  exit /b 1
)
echo Откройте: http://127.0.0.1:%MARKETMIND_WEB_PORT%/projects
echo Для безопасной остановки нажмите Ctrl+C в этом окне.

"%PYTHON%" %PYTHON_ARGS% -m app.main --web --host 127.0.0.1 --port "%MARKETMIND_WEB_PORT%"
