@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM Abre o programa direto do código, com o console de depuração.
REM Rode o 1_instalar_e_gerar_exe.bat uma vez antes (ele baixa as bibliotecas e o yt-dlp/ffmpeg).
if not exist ".venv\Scripts\python.exe" (
  echo Rode primeiro o 1_instalar_e_gerar_exe.bat
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
python app.py --debug
pause
