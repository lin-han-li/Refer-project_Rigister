@echo off
setlocal EnableExtensions
chcp 65001 >nul

set "SCRIPT_DIR=%~dp0"
set "SCRIPT_PATH=%SCRIPT_DIR%ncs_register.py"

pushd "%SCRIPT_DIR%" >nul

if not exist "%SCRIPT_PATH%" (
    echo [ERROR] Script not found: "%SCRIPT_PATH%"
    popd >nul
    pause
    exit /b 1
)

echo ============================================
echo   NCS Register Launcher
echo ============================================
echo.
set "ACCOUNT_COUNT="
set /p "ACCOUNT_COUNT=Enter account count (blank = script default): "

if defined ACCOUNT_COUNT (
    echo(%ACCOUNT_COUNT%| findstr /r /c:"^[1-9][0-9]*$" >nul
    if errorlevel 1 (
        echo [ERROR] Count must be a positive integer.
        popd >nul
        pause
        exit /b 1
    )
)

set "PYTHON_CMD="
set "PYTHON_FALLBACK="

python -c "import curl_cffi" >nul 2>nul && set "PYTHON_CMD=python"
if not defined PYTHON_CMD py -3.11 -c "import curl_cffi" >nul 2>nul && set "PYTHON_CMD=py -3.11"
if not defined PYTHON_CMD py -3 -c "import curl_cffi" >nul 2>nul && set "PYTHON_CMD=py -3"

if not defined PYTHON_CMD (
    python -V >nul 2>nul && set "PYTHON_FALLBACK=python"
    if not defined PYTHON_FALLBACK py -3.11 -V >nul 2>nul && set "PYTHON_FALLBACK=py -3.11"
    if not defined PYTHON_FALLBACK py -3 -V >nul 2>nul && set "PYTHON_FALLBACK=py -3"
)

if defined PYTHON_CMD (
    echo [INFO] Using interpreter: %PYTHON_CMD%
    if defined ACCOUNT_COUNT (
        call %PYTHON_CMD% "%SCRIPT_PATH%" --count "%ACCOUNT_COUNT%"
    ) else (
        call %PYTHON_CMD% "%SCRIPT_PATH%"
    )
    set "EXIT_CODE=%ERRORLEVEL%"
    goto :done
)

if defined PYTHON_FALLBACK (
    echo [ERROR] Python was found, but required package curl_cffi is missing.
    echo [TIP] Run this once:
    echo       %PYTHON_FALLBACK% -m pip install -r "%SCRIPT_DIR%requirements.txt"
    set "EXIT_CODE=1"
    goto :done
)

echo [ERROR] Python interpreter not found. Install Python or add py/python to PATH.
set "EXIT_CODE=1"

:done
popd >nul
echo.
pause
exit /b %EXIT_CODE%
