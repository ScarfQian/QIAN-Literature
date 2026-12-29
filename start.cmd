@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Run install.cmd in this folder first.
    popd
    exit /b 1
)
".venv\Scripts\python.exe" -B -X utf8 "skills\qian-literature\scripts\desk.py" --open %*
set "result=%errorlevel%"
popd
exit /b %result%
