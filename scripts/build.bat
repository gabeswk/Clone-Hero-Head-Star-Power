@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0\.."

if not exist ".venv\Scripts\activate.bat" (
    echo [ERRO] Ambiente virtual nao encontrado. Execute scripts\setup.bat primeiro.
    pause
    exit /b 1
)
call ".venv\Scripts\activate.bat"

echo [1/4] Instalando PyInstaller ...
python -m pip install -r requirements-dev.txt
if errorlevel 1 goto :fail

echo [2/4] Garantindo modelo e icones ...
python scripts\download_model.py
if errorlevel 1 goto :fail
python scripts\make_icons.py
if errorlevel 1 goto :fail

echo [3/4] Gerando executavel (modo onedir) ...
pyinstaller clone-hero-head-sp.spec --noconfirm --clean
if errorlevel 1 goto :fail

echo [4/4] Concluido.
echo Executavel: dist\CloneHeroHeadStarPower\CloneHeroHeadStarPower.exe
echo Distribua a pasta dist\CloneHeroHeadStarPower inteira (ex.: compactada em .zip).
pause
exit /b 0

:fail
echo.
echo [ERRO] Falha no build. Consulte docs\TROUBLESHOOTING.md (secao PyInstaller).
pause
exit /b 1
