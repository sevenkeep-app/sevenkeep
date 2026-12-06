@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title SevenKeep - gerando o instalador

echo.
echo  ==========================================
echo    SevenKeep - gerar o instalador
echo  ==========================================
echo.

if not exist "dist\SevenKeep\SevenKeep.exe" (
  echo [ERRO] Rode primeiro o 1_instalar_e_gerar_exe.bat
  pause
  exit /b 1
)

call :acharISCC
if not defined ISCC (
  echo [1/2] Instalando o Inno Setup ^(ferramenta gratuita que cria o instalador^)...
  winget install --id JRSoftware.InnoSetup -e --silent --accept-package-agreements --accept-source-agreements
  call :acharISCC
)
if not defined ISCC (
  echo [ERRO] Não encontrei o Inno Setup.
  echo Baixe e instale em https://jrsoftware.org/isdl.php e rode este arquivo de novo.
  pause
  exit /b 1
)

echo [2/2] Gerando o instalador...
"%ISCC%" /Qp "instalador.iss" || goto :erro

echo.
echo  ==========================================
echo    Pronto! O instalador está em:
echo    %cd%\instalador
echo  ==========================================
echo  É esse arquivo único que você leva para as igrejas.
echo.
start "" "instalador"
pause
exit /b 0

:acharISCC
set "ISCC="
for %%P in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe") do (
  if exist "%%~P" set "ISCC=%%~P"
)
exit /b 0

:erro
echo.
echo [ERRO] Algo deu errado. Tire um print desta janela e mande para o Claude.
pause
exit /b 1
