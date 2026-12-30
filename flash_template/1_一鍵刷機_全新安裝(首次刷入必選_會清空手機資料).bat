@echo off
chcp 65001 >nul
title 小米 11T Pro (vili) ColorOS 17 + SukiSU Nova 一鍵全新刷機
color 0b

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
echo   小米 11T Pro (vili) ColorOS 17 + SukiSU Nova 一鍵全新安裝
echo   【警告】全新安裝會清空手機所有資料，請先備份相片同重要檔案！
echo   【安全】本腳本絕唔會刷寫 bootloader / modem / persist / efs
echo ================================================================
echo.
echo 請將手機關機，長按「音量減鍵 + 電源鍵」進入 FASTBOOT 畫面，
echo 再用 USB 線插落電腦，準備好就按任意鍵繼續...
pause >nul

echo.
echo [1/9] 等待連接 FASTBOOT 手機...
"%FB%" wait-for-device

echo [2/9] 檢查機型是否為 vili (小米 11T Pro)...
set "PROD="
for /f "tokens=2" %%A in ('"%FB%" getvar product 2^>^&1 ^| findstr /i "^product:"') do set "PROD=%%A"
echo 偵測到機型代碼：%PROD%
if /i not "%PROD%"=="vili" (
    color 0c
    echo.
    echo [危險中止] 偵測到嘅手機唔係小米 11T Pro (vili)！為免變磚已立即停止。
    pause
    exit /b 2
)

echo [3/9] 切換至 Slot A...
"%FB%" set_active a || goto :fail

echo [4/9] 刷入 vbmeta_a (關閉 AVB 校驗)...
"%FB%" --disable-verity --disable-verification flash vbmeta_a "%IMG%\vbmeta.img" || goto :fail

echo [5/9] 刷入 vbmeta_system_a (關閉系統 AVB 校驗)...
"%FB%" --disable-verity --disable-verification flash vbmeta_system_a "%IMG%\vbmeta_system.img" || goto :fail

echo [6/9] 刷入 dtbo_a...
"%FB%" flash dtbo_a "%IMG%\dtbo.img" || goto :fail

echo [7/9] 刷入 boot_a (5.4.302 + SukiSU Nova 內核)...
"%FB%" flash boot_a "%IMG%\boot.img" || goto :fail

echo [8/9] 刷入 vendor_boot_a...
"%FB%" flash vendor_boot_a "%IMG%\vendor_boot.img" || goto :fail

echo [9/9] 刷入 super 系統分區 (約需 2~4 分鐘，千祈唔好拔線！)...
"%FB%" flash super "%IMG%\super.img" || goto :fail

echo 正在格式化用戶資料 (userdata + metadata)...
"%FB%" -w || goto :fail

echo 全部完成！正在自動重新啟動手機...
"%FB%" reboot

color 0a
echo.
echo ================================================================
echo   刷機完成！手機首次開機約需 3~5 分鐘，請耐心等候。
echo   進入桌面後會自動安裝 SukiSU Nova 同 Google Play 商店。
echo ================================================================
pause
exit /b 0

:fail
color 0c
echo.
echo [錯誤] 刷機過程出現失敗！請唔好拔線，檢查 USB 線/驅動後再試。
pause
exit /b 1
