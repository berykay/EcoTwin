@echo off
cd /d "%~dp0"
docker compose up --build -d --wait
if errorlevel 1 (
  echo EcoTwin baslatilamadi. Docker Desktop durumunu ve docker compose logs ciktisini kontrol edin.
  pause
  exit /b 1
)
start "" "http://localhost:5173"
