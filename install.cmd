@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" goto installed
where.exe uv.exe >nul 2>&1
if not errorlevel 1 goto useuv
where.exe py.exe >nul 2>&1
if not errorlevel 1 (
    py -3.12 -V >nul 2>&1
    if not errorlevel 1 goto usepy
)
where.exe python.exe >nul 2>&1
if errorlevel 1 goto needpython
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if errorlevel 1 goto needpython
python -B -X utf8 install.py %*
goto done
:installed
".venv\Scripts\python.exe" -B -X utf8 install.py %*
goto done
:useuv
uv run --no-project --python 3.12 python -B -X utf8 install.py %*
goto done
:usepy
py -3.12 -B -X utf8 install.py %*
goto done
:needpython
echo Install uv or Python 3.12 for this user, then run install.cmd again. See README.md.
popd
exit /b 1
:done
set "result=%errorlevel%"
popd
exit /b %result%
