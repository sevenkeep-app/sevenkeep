@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title SevenKeep - gerando o exe único

echo.
echo  ==========================================
echo    SevenKeep - gerar um .exe único
echo  ==========================================
echo  Gera um só arquivo SevenKeep.exe, fácil de levar no pendrive.
echo.

if not exist ".venv\Scripts\python.exe" goto :faltabase
if not exist "bin\yt-dlp.exe" goto :faltabase
if not exist "bin\ffmpeg.exe" goto :faltabase

call ".venv\Scripts\activate.bat"
echo Gerando... (leva 1 a 3 minutos)
python gerar_inventario.py >nul || goto :erro
pyinstaller --noconfirm --clean --onefile --windowed --name "SevenKeep" ^
  --icon "assets\icone.ico" --splash "assets\splash.png" ^
  --add-data "web;web" --add-data "bin;bin" --add-data "legal;legal" ^
  --distpath "dist_exe_unico" --workpath "build_exe_unico" ^
  app.py || goto :erro

echo.
echo  ==========================================
echo    Pronto! Arquivo único em:
echo    %cd%\dist_exe_unico\SevenKeep.exe
echo  ==========================================
echo  Copie só esse arquivo para o pendrive.
echo.
start "" "dist_exe_unico"
pause
exit /b 0

:faltabase
echo [ERRO] Rode primeiro o 1_instalar_e_gerar_exe.bat (ele baixa o yt-dlp, o ffmpeg e as bibliotecas).
pause
exit /b 1

:erro
echo.
echo [ERRO] Algo deu errado. Tire um print desta janela e mande para o Claude.
pause
exit /b 1
