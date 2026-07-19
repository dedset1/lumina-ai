@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  ========================================
echo   Lumina — ИИ без API-ключа
echo  ========================================
echo.
echo  Gemini не просит ключ, потому что Google
echo  держит модель у себя. У нас модель будет
echo  на твоём компьютере — тоже бесплатно.
echo.

set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if exist "%OLLAMA_EXE%" goto ready
where ollama >nul 2>&1 && goto ready

echo  [1/2] Установка Ollama...
echo  Сейчас откроется установщик — нажми Next/Install.
echo.
if exist "%TEMP%\OllamaSetup.exe" (
  start /wait "" "%TEMP%\OllamaSetup.exe"
) else (
  echo  Скачиваю установщик...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://ollama.com/download/OllamaSetup.exe' -OutFile ($env:TEMP+'\OllamaSetup.exe')"
  start /wait "" "%TEMP%\OllamaSetup.exe"
)

if not exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
  where ollama >nul 2>&1 || (
    echo.
    echo  Ollama ещё не установлена. Установи и снова запусти этот файл.
    start https://ollama.com/download
    pause
    exit /b 1
  )
)

:ready
echo  [2/2] Скачиваю модель llama3.2:3b (~2 ГБ, один раз)...
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
  set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
) else (
  set "OLLAMA_EXE=ollama"
)

REM запуск сервиса Ollama
start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" 2>nul
timeout /t 4 /nobreak >nul

"%OLLAMA_EXE%" pull llama3.2:3b
if errorlevel 1 (
  echo  Не удалось скачать модель. Проверь интернет и попробуй ещё раз.
  pause
  exit /b 1
)

echo.
echo  Готово! Открываю Lumina...
echo  ПК: http://127.0.0.1:8765
echo  Телефон — в той же Wi-Fi, адрес покажет start.bat
echo.
start http://127.0.0.1:8765
"C:\Users\sumak\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m uvicorn app:app --host 0.0.0.0 --port 8765
pause
