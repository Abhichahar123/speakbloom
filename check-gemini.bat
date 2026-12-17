@echo off
rem Checks the Gemini (AI feedback) setup. Double-click this file, or run check-gemini.bat in a terminal.
rem Sends a fixed sample answer only (none of your recordings) and never prints your API key.
setlocal
cd /d "%~dp0"
title SpeakBloom Gemini check

set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo  uv is not installed yet. Double-click start.bat once first, then run this again.
  goto :end
)

echo.
echo  Checking Gemini. This can take up to a few minutes.
echo.
pushd backend
uv run --no-dev --python 3.12 python -m app.check_gemini
popd

:end
echo.
echo  Copy everything above and send it to Claude.
pause
