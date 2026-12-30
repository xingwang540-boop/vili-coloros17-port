@echo off
chcp 65001 >nul
title 小米 11T Pro (vili) ColorOS 17 + SukiSU Nova 保留資料更新
color 0e

set "DIR=%~dp0"
set "FB=%DIR%platform-tools\fastboot.exe"
set "IMG=%DIR%images"

if not exist "%FB%" (
    echo [錯誤] 搵唔到 platform-tools\fastboot.exe，請確認已完整解壓縮！
    pause
    exit /b 1
)
for %%F in (vbmeta.img vbmeta_system.img dtbo.img boot.img vendor_boot.img super.img) do (
    if not exist "%IMG%\%%F" (
        echo [錯誤] 缺少刷機映像檔：images\%%F
        pause
        exit /b 1
    )
)

echo ================================================================
echo   小米 11T Pro (vili) ColorOS 17 保留資料更新 (僅限同 ROM 升級)
echo   如果你係第一次由 MIUI/HyperOS/AOSP 刷入，請改用「1_一鍵刷機_全新安裝」！
echo ================================================================
echo.
echo 請進入 FASTBOOT 畫面並連接電腦 USB，按任意鍵開始更新...
pause >nul

"%FB%" wait-for-device
set "PROD="
for /f "tokens=2" %%A in ('"%FB%" getvar product 2^>^&1 ^| findstr /i "^product:"') do set "PROD=%%A"
if /i not "%PROD%"=="vili" (
    color 0c
    echo [危險中止] 偵測到嘅手機唔係 vili (%PROD%)！
    pause
    exit /b 2
)

"%FB%" set_active a || goto :fail
"%FB%" --disable-verity --disable-verification flash vbmeta_a "%IMG%\vbmeta.img" || goto :fail
"%FB%" --disable-verity --disable-verification flash vbmeta_system_a "%IMG%\vbmeta_system.img" || goto :fail
"%FB%" flash dtbo_a "%IMG%\dtbo.img" || goto :fail
"%FB%" flash boot_a "%IMG%\boot.img" || goto :fail
"%FB%" flash vendor_boot_a "%IMG%\vendor_boot.img" || goto :fail
"%FB%" flash super "%IMG%\super.img" || goto :fail
"%FB%" reboot

color 0a
echo 更新完成！手機正在重新啟動。
pause
exit /b 0

:fail
color 0c
echo [錯誤] 更新失敗！請檢查 USB 連接後再試。
pause
exit /b 1
