@echo off
pushd "%~dp0"
set "TMPPS=%TEMP%\vili_merge_extract_%RANDOM%.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$s = [System.IO.File]::ReadAllText((Join-Path (Get-Location).Path '%~nx0'), [System.Text.Encoding]::ASCII); $i = $s.IndexOf('###PS_BEGIN###'); [System.IO.File]::WriteAllText($env:TMPPS, $s.Substring($i + 14), [System.Text.Encoding]::UTF8)"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%TMPPS%"
set "EC=%ERRORLEVEL%"
del /f /q "%TMPPS%" >nul 2>&1
popd
exit /b %EC%
###PS_BEGIN###
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$dir = (Get-Location).Path
Write-Host '================================================================' -ForegroundColor Cyan
Write-Host '  Xiaomi 11T Pro (vili) ColorOS 17 - Merge & Extract Tool' -ForegroundColor Cyan
Write-Host '================================================================' -ForegroundColor Cyan
$parts = @('00','01','02','03') | ForEach-Object { Join-Path $dir ('ColorOS17-vili-SukiSU-v1.0.tar.zst.part-' + $_) }
foreach ($fp in $parts) {
    if (-not (Test-Path -LiteralPath $fp)) {
        Write-Host ('[ERROR] Missing part file: ' + (Split-Path $fp -Leaf)) -ForegroundColor Red
        Write-Host 'Please download part-00 through part-03 into this same folder!' -ForegroundColor Yellow
        Read-Host 'Press Enter to exit' | Out-Null
        exit 1
    }
}
if (-not (Get-Command tar.exe -ErrorAction SilentlyContinue)) {
    Write-Host '[ERROR] Built-in tar.exe not found (Windows 10/11 required).' -ForegroundColor Red
    Read-Host 'Press Enter to exit' | Out-Null
    exit 1
}
Write-Host '[1/3] Merging and extracting 4 parts (1-2 minutes)...' -ForegroundColor Cyan
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = 'tar.exe'
$psi.Arguments = '--zstd -xf - -C "' + $dir + '"'
$psi.UseShellExecute = $false
$psi.RedirectStandardInput = $true
$p = [System.Diagnostics.Process]::Start($psi)
$buf = New-Object byte[] (16MB)
foreach ($fp in $parts) {
    Write-Host ('  Reading: ' + (Split-Path $fp -Leaf))
    $fs = [System.IO.File]::OpenRead($fp)
    try {
        while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) {
            $p.StandardInput.BaseStream.Write($buf, 0, $n)
        }
    } finally { $fs.Dispose() }
}
$p.StandardInput.Close()
$p.WaitForExit()
if ($p.ExitCode -ne 0) {
    Write-Host ('[ERROR] Extraction failed (exit=' + $p.ExitCode + '). Ensure 15 GB free space.') -ForegroundColor Red
    Read-Host 'Press Enter to exit' | Out-Null
    exit 2
}
$pkg = Join-Path $dir ([System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('Uk9NX+aIkOWTgV/kuIDpjbXliLfmqZ/ljIU=')))
if (-not (Test-Path -LiteralPath (Join-Path $pkg 'images\super.img'))) {
    Write-Host '[ERROR] Extracted folder missing images\super.img!' -ForegroundColor Red
    Read-Host 'Press Enter to exit' | Out-Null
    exit 3
}
Write-Host '[2/3] Installing updated UTF-8 safe one-click flash scripts...' -ForegroundColor Cyan
[System.IO.File]::WriteAllBytes((Join-Path $pkg 'flash_helper.ps1'), [Convert]::FromBase64String('77u/cGFyYW0oDQogICAgW1ZhbGlkYXRlU2V0KCJDbGVhbiIsICJLZWVwIildDQogICAgW3N0cmluZ10kTW9kZSA9ICJDbGVhbiIsDQogICAgW3N3aXRjaF0kQ2hlY2tPbmx5DQopDQoNCiRFcnJvckFjdGlvblByZWZlcmVuY2UgPSAiQ29udGludWUiDQpbQ29uc29sZV06Ok91dHB1dEVuY29kaW5nID0gW1N5c3RlbS5UZXh0LkVuY29kaW5nXTo6VVRGOA0KJE91dHB1dEVuY29kaW5nID0gW1N5c3RlbS5UZXh0LkVuY29kaW5nXTo6VVRGOA0KDQokZmIgPSBKb2luLVBhdGggJFBTU2NyaXB0Um9vdCAicGxhdGZvcm0tdG9vbHNcZmFzdGJvb3QuZXhlIg0KJGltZ0RpciA9IEpvaW4tUGF0aCAkUFNTY3JpcHRSb290ICJpbWFnZXMiDQoNCmZ1bmN0aW9uIFBhdXNlLUV4aXQoW2ludF0kY29kZSkgew0KICAgIFdyaXRlLUhvc3QgIiINCiAgICBpZiAoLW5vdCAkQ2hlY2tPbmx5KSB7DQogICAgICAgIFJlYWQtSG9zdCAi5oyJIEVudGVyIOmNtemXnOmWieimlueqlyIgfCBPdXQtTnVsbA0KICAgIH0NCiAgICBleGl0ICRjb2RlDQp9DQoNCmlmICgtbm90IChUZXN0LVBhdGggLUxpdGVyYWxQYXRoICRmYikpIHsNCiAgICBXcml0ZS1Ib3N0ICJb6Yyv6KqkXSDmkLXllJTliLAgcGxhdGZvcm0tdG9vbHNcZmFzdGJvb3QuZXhl77yM6KuL56K66KqN5bey5a6M5pW06Kej5aOT57iu77yBIiAtRm9yZWdyb3VuZENvbG9yIFJlZA0KICAgIFBhdXNlLUV4aXQgMQ0KfQ0KDQokcmVxSW1ncyA9IEAoInZibWV0YS5pbWciLCAidmJtZXRhX3N5c3RlbS5pbWciLCAiZHRiby5pbWciLCAiYm9vdC5pbWciLCAidmVuZG9yX2Jvb3QuaW1nIiwgInN1cGVyLmltZyIpDQpmb3JlYWNoICgkZiBpbiAkcmVxSW1ncykgew0KICAgICRmcCA9IEpvaW4tUGF0aCAkaW1nRGlyICRmDQogICAgaWYgKC1ub3QgKFRlc3QtUGF0aCAtTGl0ZXJhbFBhdGggJGZwKSkgew0KICAgICAgICBXcml0ZS1Ib3N0ICJb6Yyv6KqkXSDnvLrlsJHliLfmqZ/mmKDlg4/mqpTvvJppbWFnZXNcJGYiIC1Gb3JlZ3JvdW5kQ29sb3IgUmVkDQogICAgICAgIFBhdXNlLUV4aXQgMQ0KICAgIH0NCn0NCg0KaWYgKC1ub3QgJENoZWNrT25seSkgew0KICAgIFdyaXRlLUhvc3QgIj09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT0iIC1Gb3JlZ3JvdW5kQ29sb3IgQ3lhbg0KICAgIGlmICgkTW9kZSAtZXEgIkNsZWFuIikgew0KICAgICAgICAkSG9zdC5VSS5SYXdVSS5XaW5kb3dUaXRsZSA9ICLlsI/nsbMgMTFUIFBybyAodmlsaSkgQ29sb3JPUyAxNyArIFN1a2lTVSBOb3ZhIOS4gOmNteWFqOaWsOWuieijnSINCiAgICAgICAgV3JpdGUtSG9zdCAiICDlsI/nsbMgMTFUIFBybyAodmlsaSkgQ29sb3JPUyAxNyArIFN1a2lTVSBOb3ZhIOS4gOmNteWFqOaWsOWuieijnSIgLUZvcmVncm91bmRDb2xvciBDeWFuDQogICAgICAgIFdyaXRlLUhvc3QgIiAg44CQ6K2m5ZGK44CR5YWo5paw5a6J6KOd5pyD5riF56m65omL5qmf5omA5pyJ6LOH5paZ77yM6KuL5YWI5YKZ5Lu955u454mH5ZCM6YeN6KaB5qqU5qGI77yBIiAtRm9yZWdyb3VuZENvbG9yIFllbGxvdw0KICAgIH0gZWxzZSB7DQogICAgICAgICRIb3N0LlVJLlJhd1VJLldpbmRvd1RpdGxlID0gIuWwj+exsyAxMVQgUHJvICh2aWxpKSBDb2xvck9TIDE3ICsgU3VraVNVIE5vdmEg5L+d55WZ6LOH5paZ5pu05pawIg0KICAgICAgICBXcml0ZS1Ib3N0ICIgIOWwj+exsyAxMVQgUHJvICh2aWxpKSBDb2xvck9TIDE3IOS/neeVmeizh+aWmeabtOaWsCAo5YOF6ZmQ5ZCMIFJPTSDljYfntJopIiAtRm9yZWdyb3VuZENvbG9yIFllbGxvdw0KICAgICAgICBXcml0ZS1Ib3N0ICIgIOmmluasoeeUsSBNSVVJIC8gSHlwZXJPUyAvIEFPU1Ag5Yi35YWl6KuL5pS555So44CM5YWo5paw5a6J6KOd44CN77yBIiAtRm9yZWdyb3VuZENvbG9yIFllbGxvdw0KICAgIH0NCiAgICBXcml0ZS1Ib3N0ICIgIOOAkOWuieWFqOOAkeacrOiFs+acrOe1leWUlOacg+WIt+WvqyBib290bG9hZGVyIC8gbW9kZW0gLyBwZXJzaXN0IC8gZWZzIiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuDQogICAgV3JpdGUtSG9zdCAiPT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PSIgLUZvcmVncm91bmRDb2xvciBDeWFuDQogICAgV3JpdGUtSG9zdCAiIg0KICAgIFJlYWQtSG9zdCAi56K66KqN5omL5qmf5bey6Zec5qmf5Lim6ZW35oyJ44CM6Z+z6YeP5ribICsg6Zu75rqQ6Y2144CN5YWlIEZBU1RCT09U77yM5YaN5o+S5aW9IFVTQiDnt5rvvIzmjIkgRW50ZXIg6ZaL5aeL5Yi35qmfIiB8IE91dC1OdWxsDQp9DQoNCldyaXRlLUhvc3QgIiINCldyaXRlLUhvc3QgIlsxLzhdIOmAo+aOpSBGQVNUQk9PVCDmiYvmqZ/kuKbmqqLmn6XmqZ/lnovmmK/lkKbngrogdmlsaSAo5bCP57GzIDExVCBQcm8pLi4uIiAtRm9yZWdyb3VuZENvbG9yIEN5YW4NCiRwcm9kT3V0ID0gKCgmICRmYiBnZXR2YXIgcHJvZHVjdCAyPiYxIHwgRm9yRWFjaC1PYmplY3QgeyAiJF8iIH0pIC1qb2luICJgbiIpDQokcHJvZCA9ICIiDQppZiAoJHByb2RPdXQgLW1hdGNoICcoP20pXnByb2R1Y3Q6XHMqKFxTKyknKSB7DQogICAgJHByb2QgPSAkTWF0Y2hlc1sxXS5UcmltKCkNCn0NCldyaXRlLUhvc3QgIuWBtea4rOWIsOapn+Wei+S7o+eivO+8miRwcm9kIg0KaWYgKCRwcm9kIC1pbmUgInZpbGkiKSB7DQogICAgV3JpdGUtSG9zdCAiIg0KICAgIFdyaXRlLUhvc3QgIlvljbHpmqrkuK3mraJdIOWBtea4rOWIsOWYheaJi+apn+WUlOS/guWwj+exsyAxMVQgUHJvICh2aWxpKe+8geeCuuWFjeiuiuejmuW3sueri+WNs+WBnOatouOAgiIgLUZvcmVncm91bmRDb2xvciBSZWQNCiAgICBXcml0ZS1Ib3N0ICJGYXN0Ym9vdCDljp/lp4vlm57lgrPvvJokcHJvZE91dCIgLUZvcmVncm91bmRDb2xvciBEYXJrR3JheQ0KICAgIFBhdXNlLUV4aXQgMg0KfQ0KDQppZiAoJENoZWNrT25seSkgew0KICAgIFdyaXRlLUhvc3QgIkNIRUNLX09OTFlfUEFTUzogcHJvZHVjdD12aWxpIiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuDQogICAgZXhpdCAwDQp9DQoNCmZ1bmN0aW9uIEludm9rZS1TdGVwKFtzdHJpbmddJGxhYmVsLCBbc3RyaW5nW11dJGZiQXJncykgew0KICAgIFdyaXRlLUhvc3QgJGxhYmVsIC1Gb3JlZ3JvdW5kQ29sb3IgQ3lhbg0KICAgICYgJGZiIEBmYkFyZ3MNCiAgICBpZiAoJExBU1RFWElUQ09ERSAtbmUgMCkgew0KICAgICAgICBXcml0ZS1Ib3N0ICIiDQogICAgICAgIFdyaXRlLUhvc3QgIlvpjK/oqqRdIOWIt+apn+mBjueoi+WHuuePvuWkseaVlyAoZXhpdD0kTEFTVEVYSVRDT0RFKe+8geiri+WUlOWlveaLlOe3mu+8jOaqouafpSBVU0Ig57eaL+mpheWLleW+jOWGjeippuOAgiIgLUZvcmVncm91bmRDb2xvciBSZWQNCiAgICAgICAgUGF1c2UtRXhpdCAxDQogICAgfQ0KfQ0KDQpJbnZva2UtU3RlcCAiWzIvOF0g5YiH5o+b6IezIFNsb3QgQS4uLiIgQCgic2V0X2FjdGl2ZSIsICJhIikNCkludm9rZS1TdGVwICJbMy84XSDliLflhaUgdmJtZXRhX2EgKOmXnOmWiSBBVkIg5qCh6amXKS4uLiIgQCgiLS1kaXNhYmxlLXZlcml0eSIsICItLWRpc2FibGUtdmVyaWZpY2F0aW9uIiwgImZsYXNoIiwgInZibWV0YV9hIiwgKEpvaW4tUGF0aCAkaW1nRGlyICJ2Ym1ldGEuaW1nIikpDQpJbnZva2UtU3RlcCAiWzQvOF0g5Yi35YWlIHZibWV0YV9zeXN0ZW1fYSAo6Zec6ZaJ57O757WxIEFWQiDmoKHpqZcpLi4uIiBAKCItLWRpc2FibGUtdmVyaXR5IiwgIi0tZGlzYWJsZS12ZXJpZmljYXRpb24iLCAiZmxhc2giLCAidmJtZXRhX3N5c3RlbV9hIiwgKEpvaW4tUGF0aCAkaW1nRGlyICJ2Ym1ldGFfc3lzdGVtLmltZyIpKQ0KSW52b2tlLVN0ZXAgIls1LzhdIOWIt+WFpSBkdGJvX2EuLi4iIEAoImZsYXNoIiwgImR0Ym9fYSIsIChKb2luLVBhdGggJGltZ0RpciAiZHRiby5pbWciKSkNCkludm9rZS1TdGVwICJbNi84XSDliLflhaUgYm9vdF9hICg1LjQuMzAyICsgU3VraVNVIE5vdmEg5YWn5qC4KS4uLiIgQCgiZmxhc2giLCAiYm9vdF9hIiwgKEpvaW4tUGF0aCAkaW1nRGlyICJib290LmltZyIpKQ0KSW52b2tlLVN0ZXAgIls3LzhdIOWIt+WFpSB2ZW5kb3JfYm9vdF9hLi4uIiBAKCJmbGFzaCIsICJ2ZW5kb3JfYm9vdF9hIiwgKEpvaW4tUGF0aCAkaW1nRGlyICJ2ZW5kb3JfYm9vdC5pbWciKSkNCkludm9rZS1TdGVwICJbOC84XSDliLflhaUgc3VwZXIg57O757Wx5YiG5Y2AICjntITpnIAgMn40IOWIhumQmO+8jOWNg+eliOWUlOWlveaLlOe3mu+8gSkuLi4iIEAoImZsYXNoIiwgInN1cGVyIiwgKEpvaW4tUGF0aCAkaW1nRGlyICJzdXBlci5pbWciKSkNCg0KaWYgKCRNb2RlIC1lcSAiQ2xlYW4iKSB7DQogICAgSW52b2tlLVN0ZXAgIuato+WcqOagvOW8j+WMlueUqOaItuizh+aWmSAodXNlcmRhdGEgKyBtZXRhZGF0YSkuLi4iIEAoIi13IikNCn0NCg0KSW52b2tlLVN0ZXAgIuWFqOmDqOWujOaIkO+8geato+WcqOiHquWLlemHjeaWsOWVn+WLleaJi+apny4uLiIgQCgicmVib290IikNCg0KV3JpdGUtSG9zdCAiIg0KV3JpdGUtSG9zdCAiPT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PSIgLUZvcmVncm91bmRDb2xvciBHcmVlbg0KV3JpdGUtSG9zdCAiICDliLfmqZ/lrozmiJDvvIHmiYvmqZ/pppbmrKHplovmqZ/ntITpnIAgM341IOWIhumQmO+8jOiri+iAkOW/g+etieWAmeOAgiIgLUZvcmVncm91bmRDb2xvciBHcmVlbg0KV3JpdGUtSG9zdCAiICDpgLLlhaXmoYzpnaLlvozmnIPoh6rli5Xlronoo50gU3VraVNVIE5vdmEg5ZCMIEdvb2dsZSBQbGF5IOWVhuW6l+OAgiIgLUZvcmVncm91bmRDb2xvciBHcmVlbg0KV3JpdGUtSG9zdCAiPT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PSIgLUZvcmVncm91bmRDb2xvciBHcmVlbg0KUGF1c2UtRXhpdCAwDQo='))
$bClean = [Convert]::FromBase64String('QGVjaG8gb2ZmDQpwdXNoZCAiJX5kcDAiDQpwb3dlcnNoZWxsLmV4ZSAtTm9Qcm9maWxlIC1FeGVjdXRpb25Qb2xpY3kgQnlwYXNzIC1GaWxlICIuXGZsYXNoX2hlbHBlci5wczEiIC1Nb2RlIENsZWFuICUqDQpzZXQgIkVDPSVFUlJPUkxFVkVMJSINCnBvcGQNCmV4aXQgL2IgJUVDJQ0K')
$bKeep  = [Convert]::FromBase64String('QGVjaG8gb2ZmDQpwdXNoZCAiJX5kcDAiDQpwb3dlcnNoZWxsLmV4ZSAtTm9Qcm9maWxlIC1FeGVjdXRpb25Qb2xpY3kgQnlwYXNzIC1GaWxlICIuXGZsYXNoX2hlbHBlci5wczEiIC1Nb2RlIEtlZXAgJSoNCnNldCAiRUM9JUVSUk9STEVWRUwlIg0KcG9wZA0KZXhpdCAvYiAlRUMlDQo=')
[System.IO.File]::WriteAllBytes((Join-Path $pkg '1_Flash_Clean_Install.bat'), $bClean)
[System.IO.File]::WriteAllBytes((Join-Path $pkg '2_Flash_Keep_Data.bat'), $bKeep)
foreach ($old in Get-ChildItem -LiteralPath $pkg -Filter '1_*.bat') {
    [System.IO.File]::WriteAllBytes($old.FullName, $bClean)
}
foreach ($old in Get-ChildItem -LiteralPath $pkg -Filter '2_*.bat') {
    [System.IO.File]::WriteAllBytes($old.FullName, $bKeep)
}
Write-Host '[3/3] Done! Opening extracted ROM folder...' -ForegroundColor Green
explorer.exe $pkg
Read-Host 'Done! Double-click 1_Flash_Clean_Install.bat inside the opened folder. Press Enter to close' | Out-Null
exit 0
