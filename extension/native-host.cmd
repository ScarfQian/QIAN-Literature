@echo off
setlocal DisableDelayedExpansion
"%~dp0..\.venv\Scripts\python.exe" -E -s -B -X utf8 "%~dp0..\skills\qian-literature\scripts\native.py" "%~1"
exit /b %errorlevel%
