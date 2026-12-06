@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title SevenKeep - gerando o programa

echo.
echo  ==========================================
echo    SevenKeep - instalação e build
echo  ==========================================
echo.

REM ---- 1. Python
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo [ERRO] Python não encontrado.
  echo Instale o Python 3.12 em https://www.python.org/downloads/
  echo e marque a opção "Add python.exe to PATH" na instalação.
  pause
  exit /b 1
)
echo [1/5] Python encontrado:
%PY% --version

REM ---- 2. Ambiente virtual + bibliotecas
if not exist ".venv\Scripts\python.exe" (
  echo [2/5] Criando ambiente virtual...
  %PY% -m venv .venv || goto :erro
) else (
  echo [2/5] Ambiente virtual já existe.
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || goto :erro

REM ---- 3. yt-dlp
if not exist bin mkdir bin
echo [3/5] Baixando o motor de download (yt-dlp 2026.11.23)...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest 'https://github.com/yt-dlp/yt-dlp/releases/download/2026.11.23/yt-dlp.exe' -OutFile 'bin\yt-dlp.exe'" || goto :erro

REM ---- 4. ffmpeg
if exist "bin\ffmpeg.exe" (
  echo [4/5] ffmpeg já baixado.
) else (
  echo [4/5] Baixando o ffmpeg ^(cerca de 90 MB, pode demorar^)...
  powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ProgressPreference='SilentlyContinue'; $z=Join-Path $env:TEMP 'ffmpeg-sk.zip'; $d=Join-Path $env:TEMP 'ffmpeg-sk';" ^
    "Invoke-WebRequest 'https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip' -OutFile $z;" ^
    "if (Test-Path $d) { Remove-Item $d -Recurse -Force }; Expand-Archive $z -DestinationPath $d -Force;" ^
    "Get-ChildItem $d -Recurse -Include ffmpeg.exe,ffprobe.exe | Copy-Item -Destination 'bin' -Force;" ^
    "Remove-Item $z -Force; Remove-Item $d -Recurse -Force" || goto :erro
)

REM ---- 5. Gerar o .exe
echo [5/5] Gerando o programa (.exe)...
python gerar_inventario.py >nul || goto :erro
pyinstaller --noconfirm --clean --windowed --name "SevenKeep" ^
  --icon "assets\icone.ico" ^
  --add-data "web;web" --add-data "bin;bin" --add-data "legal;legal" ^
  app.py || goto :erro

echo.
echo  ==========================================
echo    Pronto! O programa está em:
echo    %cd%\dist\SevenKeep\SevenKeep.exe
echo  ==========================================
echo  Para levar para a igreja, copie a pasta inteira dist\SevenKeep.
echo.

REM atalho na área de trabalho
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\SevenKeep.lnk'); $s.TargetPath='%cd%\dist\SevenKeep\SevenKeep.exe'; $s.WorkingDirectory='%cd%\dist\SevenKeep'; $s.Save()" >nul 2>nul
echo  Criei um atalho "SevenKeep" na área de trabalho.
echo.
start "" "dist\SevenKeep"
pause
exit /b 0

:erro
echo.
echo [ERRO] Algo deu errado na etapa acima. Tire um print desta janela e mande para o Claude.
pause
exit /b 1
