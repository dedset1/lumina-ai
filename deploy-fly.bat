@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=C:\Program Files\Git\bin;%CD%\.tools\fly;%PATH%"

echo.
echo  === Деплой Lumina на Fly.io ===
echo.
echo  1) Нужен бесплатный аккаунт: https://fly.io/signup
echo  2) Нужен ключ Gemini: https://aistudio.google.com/apikey
echo.

if not exist ".tools\fly\flyctl.exe" (
  echo  Скачай flyctl вручную, если его нет.
  pause
  exit /b 1
)

echo  Сейчас откроется браузер для входа в Fly.io...
.tools\fly\flyctl.exe auth login
if errorlevel 1 (
  echo  Не удалось войти.
  pause
  exit /b 1
)

echo.
set /p GEMKEY="Вставь ключ Gemini (AIza...) и нажми Enter: "
if "%GEMKEY%"=="" (
  echo  Без ключа деплой бесполезен — чат не ответит.
  pause
  exit /b 1
)

echo  Создаю приложение (если ещё нет)...
.tools\fly\flyctl.exe apps create lumina-sumak --org personal 2>nul

echo  Сохраняю секрет GEMINI_API_KEY...
.tools\fly\flyctl.exe secrets set GEMINI_API_KEY=%GEMKEY% LUMINA_MODE=gemini LUMINA_MODEL=gemini-2.0-flash -a lumina-sumak

echo  Деплой...
.tools\fly\flyctl.exe deploy -a lumina-sumak --ha=false

echo.
echo  Готово. Открой:
.tools\fly\flyctl.exe apps open -a lumina-sumak
echo  Или: https://lumina-sumak.fly.dev
echo.
pause
