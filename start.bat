@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  Lumina — ИИ-помощник
echo.
echo  На этом ПК:     http://127.0.0.1:8765
for /f "tokens=*" %%i in ('powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike \"127.*\" -and $_.PrefixOrigin -ne \"WellKnown\" } | Select-Object -First 1 -ExpandProperty IPAddress)"') do set LAN=%%i
if defined LAN (
  echo  С телефона Wi-Fi: http://%LAN%:8765
  echo.
  echo  ПК и телефон — в одной сети. Ollama должна быть запущена на ПК.
) else (
  echo  С телефона: узнай IP ПК в настройках Wi-Fi и открой http://IP:8765
)
echo.
"C:\Users\sumak\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m uvicorn app:app --host 0.0.0.0 --port 8765
pause
