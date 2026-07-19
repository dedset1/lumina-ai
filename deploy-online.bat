@echo off
chcp 65001 >nul
echo.
echo  ================================================
echo   Деплой Lumina (телефон без ПК)
echo  ================================================
echo.
echo  Репозиторий уже на GitHub:
echo  https://github.com/dedset1/lumina-ai
echo.
echo  Сейчас откроется Render — нажми Apply / Deploy.
echo  Когда спросит GEMINI_API_KEY:
echo  1) Открой https://aistudio.google.com/apikey
echo  2) Create API key
echo  3) Вставь в Render
echo.
start "" "https://render.com/deploy?repo=https://github.com/dedset1/lumina-ai"
start "" "https://aistudio.google.com/apikey"
echo.
echo  После деплоя Render даст ссылку вида:
echo  https://lumina-xxxx.onrender.com
echo  Её и открывай с телефона.
echo.
pause
