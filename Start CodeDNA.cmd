@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>nul || goto missing
where uv >nul 2>nul || goto missing
uv run --locked --no-dev python -m codedna.launch
if errorlevel 1 pause
exit /b
:missing
echo Install Git and uv before launching. See README.md for setup.
pause
exit /b 1
