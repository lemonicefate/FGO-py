@echo off
setlocal
cd /d "%~dp0"
where uv >nul 2>&1 || (echo Install uv first: https://docs.astral.sh/uv/getting-started/installation/ & exit /b 1)
uv run --isolated --no-project --python 3.11 python scripts\sync_env.py %*
exit /b %errorlevel%
