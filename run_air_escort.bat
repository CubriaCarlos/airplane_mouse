@echo off
setlocal
set "APP_DIR=%~dp0"

where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "%APP_DIR%main.py" %*
) else (
    python "%APP_DIR%main.py" %*
)
