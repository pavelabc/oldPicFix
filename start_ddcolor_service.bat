@echo off
setlocal
set "ROOT=%~dp0"
set "PYTHON=%ROOT%.venv_models\Scripts\python.exe"
if defined DDCOLOR_PYTHON set "PYTHON=%DDCOLOR_PYTHON%"
if not exist "%PYTHON%" (
  echo Model Python was not found: %PYTHON%
  echo Create OldPhotoRestoration\.venv_models or set DDCOLOR_PYTHON.
  exit /b 1
)
set "DDCOLOR_HOST=127.0.0.1"
set "DDCOLOR_CPU_THREADS=4"
cd /d "%ROOT%"
"%PYTHON%" "%ROOT%ddcolor_service.py"
