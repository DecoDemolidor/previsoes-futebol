@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.local\git\cmd;%USERPROFILE%\.local\gh\bin;%PATH%"
set "UV_PYTHON_INSTALL_DIR=%USERPROFILE%\.uv\python"
set "UV_CACHE_DIR=%USERPROFILE%\.uv\cache"
set "GH_CONFIG_DIR=%USERPROFILE%\.config\gh"
rem Uso:
rem   atualizar.bat         -> pede ao GitHub uma atualização agora (a app no telemóvel fica atualizada)
rem   atualizar.bat local   -> corre tudo neste PC e abre a app em http://localhost:8000

if /i "%1"=="local" goto local

echo A pedir ao GitHub uma atualizacao agora...
gh workflow run atualizar.yml
if errorlevel 1 (
  echo.
  echo Nao foi possivel pedir ao GitHub. Experimenta: atualizar.bat local
  pause
  exit /b 1
)
echo Pedido enviado. Em 3 a 5 minutos a app fica atualizada.
echo Para acompanhar: gh run watch
pause
exit /b 0

:local
echo A atualizar neste PC...
uv run python -m pipeline.atualizar
if errorlevel 1 ( echo A atualizacao falhou. & pause & exit /b 1 )
uv run pytest -q
if errorlevel 1 ( echo Os testes falharam. & pause & exit /b 1 )
echo A abrir a app em http://localhost:8000 (fecha esta janela para parar)
start "" http://localhost:8000
uv run python -m http.server 8000 --directory site
