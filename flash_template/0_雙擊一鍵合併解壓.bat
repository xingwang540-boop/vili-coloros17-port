@echo off
chcp 65001 >nul
title 小米 11T Pro (vili) ColorOS 17 一鍵合併解壓工具
color 0b

set "DIR=%~dp0"
if "%DIR:~-1%"=="\" set "DIR=%DIR:~0,-1%"

echo ================================================================
echo   小米 11T Pro (vili) ColorOS 17 + SukiSU Nova 一鍵合併解壓
echo ================================================================
echo.

for %%P in (00 01 02 03) do (
    if not exist "%DIR%\ColorOS17-vili-SukiSU-v1.0.tar.zst.part-%%P" (
        color 0c
        echo [錯誤] 搵唔到分卷檔案：ColorOS17-vili-SukiSU-v1.0.tar.zst.part-%%P
        echo 請確認已經將 part-00 至 part-03 全部下載到同一個資料夾！
        echo.
        pause
        exit /b 1
    )
)

where tar.exe >nul 2>&1
if errorlevel 1 (
    color 0c
    echo [錯誤] 系統搵唔到內置 tar.exe（需使用 Windows 10/11）。
    pause
    exit /b 1
)

echo [1/2] 正在合併並解壓 4 個分卷，約需 1~2 分鐘，請耐心等候...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$dir = '%DIR%'; $parts = @('00','01','02','03') | ForEach-Object { Join-Path $dir ('ColorOS17-vili-SukiSU-v1.0.tar.zst.part-' + $_) }; $psi = New-Object System.Diagnostics.ProcessStartInfo; $psi.FileName = 'tar.exe'; $psi.Arguments = '--zstd -xf - -C \"' + $dir + '\"'; $psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $p = [System.Diagnostics.Process]::Start($psi); $buf = New-Object byte[] (16MB); foreach ($fp in $parts) { Write-Host ('  讀取: ' + (Split-Path $fp -Leaf)); $fs = [System.IO.File]::OpenRead($fp); try { while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) { $p.StandardInput.BaseStream.Write($buf, 0, $n) } } finally { $fs.Dispose() } }; $p.StandardInput.Close(); $p.WaitForExit(); exit $p.ExitCode"
if errorlevel 1 (
    color 0c
    echo.
    echo [錯誤] 解壓失敗！請確認硬碟有至少 15 GB 剩餘空間，或重新下載損毀分卷。
    pause
    exit /b 2
)

echo [2/2] 檢查成品檔案...
if not exist "%DIR%\ROM_成品_一鍵刷機包\images\super.img" (
    color 0c
    echo [錯誤] 解壓完成但搵唔到 ROM_成品_一鍵刷機包\images\super.img！
    pause
    exit /b 3
)

color 0a
echo.
echo ================================================================
echo   解壓完成！已為你打開「ROM_成品_一鍵刷機包」資料夾。
echo   請睇入面嘅「0_必睇_三步傻瓜刷機教學.txt」，雙擊一鍵刷機即可！
echo ================================================================
explorer "%DIR%\ROM_成品_一鍵刷機包"
pause
exit /b 0
