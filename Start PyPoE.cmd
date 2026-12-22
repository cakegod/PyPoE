@echo off
setlocal
pushd "%~dp0" || exit /b 1
where uv >nul 2>nul
if errorlevel 1 (
    echo PyPoE uses uv to set up Python and its tools.
    echo Install uv from https://docs.astral.sh/uv/getting-started/installation/
    echo Then open this file again.
    popd
    pause
    exit /b 1
)
echo Starting PyPoE. The first run downloads the tools it needs.
uv run --locked --no-dev pypoe start
set "result=%errorlevel%"
popd
pause
exit /b %result%
