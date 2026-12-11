@echo off
cd /d "%~dp0"
if not exist ".venv-fastapi\Scripts\python.exe" (
  echo Missing .venv-fastapi. See README.md for environment setup.
  exit /b 1
)
".venv-fastapi\Scripts\python.exe" -m uvicorn server:app --host 127.0.0.1 --port 8000

