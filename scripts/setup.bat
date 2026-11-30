@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0\.."
echo ==============================================
echo  Clone Hero Head Star Power - Instalacao
echo ==============================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERRO] Python nao encontrado no PATH.
    echo        Instale o Python 3.11 em https://www.python.org/downloads/windows/
    echo        e marque "Add python.exe to PATH" durante a instalacao.
    goto :fail
)

python -c "import sys; raise SystemExit(0 if (3,10)<=sys.version_info[:2]<=(3,11) else 1)"
if errorlevel 1 (
    echo [ERRO] Versao de Python incompativel com o MediaPipe 0.10.14 fixado.
    echo        Use Python 3.10 ou 3.11. Versao atual:
    python --version
    goto :fail
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Criando ambiente virtual .venv ...
    python -m venv .venv
    if errorlevel 1 goto :fail
) else (
    echo [1/4] Ambiente virtual ja existe.
)

echo [2/4] Instalando dependencias (pode demorar) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERRO] Falha ao instalar dependencias. Verifique a internet e consulte docs\TROUBLESHOOTING.md
    goto :fail
)

echo [3/4] Baixando modelo do MediaPipe ...
".venv\Scripts\python.exe" scripts\download_model.py
if errorlevel 1 (
    echo [AVISO] Modelo nao baixado. Veja models\README.md para baixar manualmente.
)

echo [4/4] Verificando instalacao ...
".venv\Scripts\python.exe" -c "import cv2, numpy, mediapipe, pynput, pystray, PIL, tkinter; print('Imports OK - mediapipe', mediapipe.__version__, '- opencv', cv2.__version__)"
if errorlevel 1 (
    echo [ERRO] Alguma biblioteca nao pode ser importada. Consulte docs\TROUBLESHOOTING.md
    goto :fail
)

echo.
echo Instalacao concluida. Execute scripts\run.bat para abrir o programa.
pause
exit /b 0

:fail
echo.
echo A instalacao nao foi concluida.
pause
exit /b 1
