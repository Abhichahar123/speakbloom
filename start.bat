@echo off
rem SpeakBloom one-click start for Windows. Double-click this file, or run start.bat in a terminal.
rem Installs what is needed (the first run takes a few minutes), then opens http://localhost:8000
setlocal
cd /d "%~dp0"
title SpeakBloom

echo.
echo  SpeakBloom is starting. Keep this window open while you use the app.
echo  To stop it, close this window or press Ctrl+C.
echo.

where node >nul 2>nul
if errorlevel 1 (
  echo  Node.js is not installed.
  echo  Install the LTS version from https://nodejs.org, then double-click start.bat again.
  goto :fail
)
node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 22 ? 0 : 1)"
if errorlevel 1 (
  echo  Your Node.js is too old. SpeakBloom needs version 22 or newer.
  echo  Install the LTS version from https://nodejs.org, then double-click start.bat again.
  goto :fail
)

set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo  [setup] Installing uv, the Python package tool. This happens only once.
  powershell -NoProfile -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  where uv >nul 2>nul
  if errorlevel 1 (
    echo  uv was installed but cannot be found. Restart your PC and double-click start.bat again.
    goto :fail
  )
)

echo  [1/3] Installing backend packages...
pushd backend
uv sync --no-dev --python 3.12
if errorlevel 1 goto :fail
popd

echo  [2/3] Building the website...
pushd frontend
call npm ci --no-audit --no-fund
if errorlevel 1 goto :fail
call npm run build
if errorlevel 1 goto :fail
popd

echo  [3/3] Starting SpeakBloom at http://localhost:8000
set "FRONTEND_DIST_DIR=%~dp0frontend\dist"
start "" cmd /c "timeout /t 5 /nobreak >nul & start http://localhost:8000"
pushd backend
uv run --no-dev --python 3.12 uvicorn app.main:app --port 8000
popd
echo.
echo  SpeakBloom has stopped.
pause
exit /b 0

:fail
echo.
echo  Something went wrong. Copy the messages above and send them to Claude.
pause
exit /b 1
