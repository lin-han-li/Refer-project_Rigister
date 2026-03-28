@echo off
setlocal EnableExtensions

for %%I in ("%~dp0.") do set "ROOT_DIR=%%~fI"

pushd "%ROOT_DIR%" >nul
node "%ROOT_DIR%\scripts\build-desktop.mjs" --target win --mode portable-only
set "EXIT_CODE=%ERRORLEVEL%"
popd >nul
exit /b %EXIT_CODE%
