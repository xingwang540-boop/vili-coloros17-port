@echo off
pushd "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\flash_helper.ps1" -Mode Clean %*
set "EC=%ERRORLEVEL%"
popd
exit /b %EC%
