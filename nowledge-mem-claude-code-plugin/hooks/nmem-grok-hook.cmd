@echo off
setlocal DisableDelayedExpansion
set "PYTHON_EXE="
for %%I in (python.exe python3.exe) do if not defined PYTHON_EXE set "PYTHON_EXE=%%~$PATH:I"
if not defined PYTHON_EXE exit /b 0
"%PYTHON_EXE%" "%~dp0..\scripts\nmem-hook-save.py" %*
exit /b %ERRORLEVEL%
