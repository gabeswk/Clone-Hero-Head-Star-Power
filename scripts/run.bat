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
python main.py %*
set CODE=%ERRORLEVEL%
if not "%CODE%"=="0" (
    echo.
    echo [ERRO] O programa terminou com codigo %CODE%.
    echo        Consulte o log em %%APPDATA%%\CloneHeroHeadStarPower\logs\ e docs\TROUBLESHOOTING.md
    pause
)
exit /b %CODE%
