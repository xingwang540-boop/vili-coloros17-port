@echo off
pushd "%~dp0"
set "TMPPS=%TEMP%\vili_merge_extract_%RANDOM%.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$s = [System.IO.File]::ReadAllText((Join-Path (Get-Location).Path '%~nx0'), [System.Text.Encoding]::ASCII); $m = '###PS_' + 'BEGIN###'; $i = $s.IndexOf($m); [System.IO.File]::WriteAllText($env:TMPPS, $s.Substring($i + $m.Length), [System.Text.Encoding]::UTF8)"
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
$manifest = Join-Path $dir 'RELEASE_PARTS_SHA256.txt'
try {
    $expected = @{}
    foreach ($row in Get-Content -LiteralPath $manifest -Encoding ASCII -ErrorAction Stop) {
        if ($row -notmatch '^([a-fA-F0-9]{64}) [ *](ColorOS17-vili-SukiSU-v1\.0\.tar\.zst\.part-([0-9]{2}))$') {
            throw 'Invalid entry in RELEASE_PARTS_SHA256.txt'
        }
        $digest = $Matches[1]
        $name = $Matches[2]
        if ($expected.ContainsKey($name)) { throw "Duplicate part: $name" }
        $expected[$name] = $digest
    }
    if ($expected.Count -eq 0) { throw 'Empty part manifest' }
    $parts = @(for ($i = 0; $i -lt $expected.Count; $i++) {
        $name = 'ColorOS17-vili-SukiSU-v1.0.tar.zst.part-{0:D2}' -f $i
        if (-not $expected.ContainsKey($name)) { throw "Missing manifest entry: $name" }
        $fp = Join-Path $dir $name
        if ((Get-FileHash -LiteralPath $fp -Algorithm SHA256 -ErrorAction Stop).Hash -ine $expected[$name]) {
            throw "SHA-256 mismatch: $name"
        }
        $fp
    })
} catch {
    Write-Host ('[ERROR] ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'Download RELEASE_PARTS_SHA256.txt and all listed part files into this folder.' -ForegroundColor Yellow
    Read-Host 'Press Enter to exit' | Out-Null
    exit 1
}
$sysTar = Join-Path $env:SystemRoot 'System32\tar.exe'
if (-not (Test-Path -LiteralPath $sysTar)) {
    Write-Host '[ERROR] Built-in Windows System32\tar.exe not found (Windows 10/11 required).' -ForegroundColor Red
    Read-Host 'Press Enter to exit' | Out-Null
    exit 1
}
Write-Host ('[1/3] Merging ' + $parts.Count + ' verified parts and extracting ROM...') -ForegroundColor Cyan
$tmpZst = Join-Path $dir '_temp_merge_vili_cos17.tar.zst'
try {
    $outFs = [System.IO.File]::Create($tmpZst)
    $buf = New-Object byte[] (16MB)
    try {
        foreach ($fp in $parts) {
            Write-Host ('  Merging: ' + (Split-Path $fp -Leaf))
            $fs = [System.IO.File]::OpenRead($fp)
            try {
                while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) {
                    $outFs.Write($buf, 0, $n)
                }
            } finally { $fs.Dispose() }
        }
    } finally { $outFs.Dispose() }
    Write-Host '  Extracting zstd tar archive...'
    & $sysTar --zstd -xf $tmpZst -C $dir
    $tarEc = $LASTEXITCODE
} finally {
    Remove-Item -LiteralPath $tmpZst -Force -ErrorAction SilentlyContinue
}
if ($tarEc -ne 0) {
    Write-Host ('[ERROR] Extraction failed (exit=' + $tarEc + '). Ensure 20 GB free space.') -ForegroundColor Red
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
[System.IO.File]::WriteAllBytes((Join-Path $pkg 'flash_helper.ps1'), [Convert]::FromBase64String('77u/cGFyYW0oCiAgICBbVmFsaWRhdGVTZXQoIkNsZWFuIiwgIktlZXAiKV0KICAgIFtzdHJpbmddJE1vZGUgPSAiQ2xlYW4iLAogICAgW3N3aXRjaF0kQ2hlY2tPbmx5CikKCiRFcnJvckFjdGlvblByZWZlcmVuY2UgPSAiQ29udGludWUiCltDb25zb2xlXTo6T3V0cHV0RW5jb2RpbmcgPSBbU3lzdGVtLlRleHQuRW5jb2RpbmddOjpVVEY4CiRPdXRwdXRFbmNvZGluZyA9IFtTeXN0ZW0uVGV4dC5FbmNvZGluZ106OlVURjgKCiRwdERpciA9IEpvaW4tUGF0aCAkUFNTY3JpcHRSb290ICJwbGF0Zm9ybS10b29scyIKJGVudjpQQVRIID0gIiRwdERpcjskZW52OlBBVEgiCiRmYiA9IEpvaW4tUGF0aCAkcHREaXIgImZhc3Rib290LmV4ZSIKJGltZ0RpciA9IEpvaW4tUGF0aCAkUFNTY3JpcHRSb290ICJpbWFnZXMiCgpmdW5jdGlvbiBQYXVzZS1FeGl0KFtpbnRdJGNvZGUpIHsKICAgIFdyaXRlLUhvc3QgIiIKICAgIGlmICgtbm90ICRDaGVja09ubHkpIHsKICAgICAgICBSZWFkLUhvc3QgIuaMiSBFbnRlciDpjbXpl5zplonoppbnqpciIHwgT3V0LU51bGwKICAgIH0KICAgIGV4aXQgJGNvZGUKfQoKaWYgKC1ub3QgKFRlc3QtUGF0aCAtTGl0ZXJhbFBhdGggJGZiKSkgewogICAgV3JpdGUtSG9zdCAiW+mMr+iqpF0g5pC15ZSU5YiwIHBsYXRmb3JtLXRvb2xzXGZhc3Rib290LmV4Ze+8jOiri+eiuuiqjeW3suWujOaVtOino+Wjk+e4ru+8gSIgLUZvcmVncm91bmRDb2xvciBSZWQKICAgIFBhdXNlLUV4aXQgMQp9CgokcmVxSW1ncyA9IEAoInZibWV0YS5pbWciLCAidmJtZXRhX3N5c3RlbS5pbWciLCAiZHRiby5pbWciLCAiYm9vdC5pbWciLCAidmVuZG9yX2Jvb3QuaW1nIiwgInN1cGVyLmltZyIpCmZvcmVhY2ggKCRmIGluICRyZXFJbWdzKSB7CiAgICAkZnAgPSBKb2luLVBhdGggJGltZ0RpciAkZgogICAgaWYgKC1ub3QgKFRlc3QtUGF0aCAtTGl0ZXJhbFBhdGggJGZwKSkgewogICAgICAgIFdyaXRlLUhvc3QgIlvpjK/oqqRdIOe8uuWwkeWIt+apn+aYoOWDj+aqlO+8mmltYWdlc1wkZiIgLUZvcmVncm91bmRDb2xvciBSZWQKICAgICAgICBQYXVzZS1FeGl0IDEKICAgIH0KfQoKaWYgKC1ub3QgJENoZWNrT25seSkgewogICAgV3JpdGUtSG9zdCAiPT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PSIgLUZvcmVncm91bmRDb2xvciBDeWFuCiAgICBpZiAoJE1vZGUgLWVxICJDbGVhbiIpIHsKICAgICAgICAkSG9zdC5VSS5SYXdVSS5XaW5kb3dUaXRsZSA9ICLlsI/nsbMgMTFUIFBybyAodmlsaSkgQ29sb3JPUyAxNyArIFN1a2lTVSBOb3ZhIOS4gOmNteWFqOaWsOWuieijnSIKICAgICAgICBXcml0ZS1Ib3N0ICIgIOWwj+exsyAxMVQgUHJvICh2aWxpKSBDb2xvck9TIDE3ICsgU3VraVNVIE5vdmEg5LiA6Y215YWo5paw5a6J6KOdIiAtRm9yZWdyb3VuZENvbG9yIEN5YW4KICAgICAgICBXcml0ZS1Ib3N0ICIgIOOAkOitpuWRiuOAkeWFqOaWsOWuieijneacg+a4heepuuaJi+apn+aJgOacieizh+aWme+8jOiri+WFiOWCmeS7veebuOeJh+WQjOmHjeimgeaqlOahiO+8gSIgLUZvcmVncm91bmRDb2xvciBZZWxsb3cKICAgIH0gZWxzZSB7CiAgICAgICAgJEhvc3QuVUkuUmF3VUkuV2luZG93VGl0bGUgPSAi5bCP57GzIDExVCBQcm8gKHZpbGkpIENvbG9yT1MgMTcgKyBTdWtpU1UgTm92YSDkv53nlZnos4fmlpnmm7TmlrAiCiAgICAgICAgV3JpdGUtSG9zdCAiICDlsI/nsbMgMTFUIFBybyAodmlsaSkgQ29sb3JPUyAxNyDkv53nlZnos4fmlpnmm7TmlrAgKOWDhemZkOWQjCBST00g5Y2H57SaKSIgLUZvcmVncm91bmRDb2xvciBZZWxsb3cKICAgICAgICBXcml0ZS1Ib3N0ICIgIOmmluasoeeUsSBNSVVJIC8gSHlwZXJPUyAvIEFPU1Ag5Yi35YWl6KuL5pS555So44CM5YWo5paw5a6J6KOd44CN77yBIiAtRm9yZWdyb3VuZENvbG9yIFllbGxvdwogICAgfQogICAgV3JpdGUtSG9zdCAiICDjgJDlronlhajjgJHmnKzohbPmnKzntZXllJTmnIPliLflr6sgYm9vdGxvYWRlciAvIG1vZGVtIC8gcGVyc2lzdCAvIGVmcyIgLUZvcmVncm91bmRDb2xvciBHcmVlbgogICAgV3JpdGUtSG9zdCAiPT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PSIgLUZvcmVncm91bmRDb2xvciBDeWFuCiAgICBXcml0ZS1Ib3N0ICIiCiAgICBSZWFkLUhvc3QgIueiuuiqjeaJi+apn+W3sumXnOapn+S4pumVt+aMieOAjOmfs+mHj+a4myArIOmbu+a6kOmNteOAjeWFpSBGQVNUQk9PVO+8jOWGjeaPkuWlvSBVU0Ig57ea77yM5oyJIEVudGVyIOmWi+Wni+WIt+apnyIgfCBPdXQtTnVsbAp9CgpXcml0ZS1Ib3N0ICIiCldyaXRlLUhvc3QgIlsxLzhdIOmAo+aOpSBGQVNUQk9PVCDmiYvmqZ/kuKbmqqLmn6XmqZ/lnovmmK/lkKbngrogdmlsaSAo5bCP57GzIDExVCBQcm8pLi4uIiAtRm9yZWdyb3VuZENvbG9yIEN5YW4KJHByb2RPdXQgPSAoKCYgJGZiIGdldHZhciBwcm9kdWN0IDI+JjEgfCBGb3JFYWNoLU9iamVjdCB7ICIkXyIgfSkgLWpvaW4gImBuIikKJHByb2QgPSAiIgppZiAoJHByb2RPdXQgLW1hdGNoICcoP20pXnByb2R1Y3Q6XHMqKFxTKyknKSB7CiAgICAkcHJvZCA9ICRNYXRjaGVzWzFdLlRyaW0oKQp9CldyaXRlLUhvc3QgIuWBtea4rOWIsOapn+Wei+S7o+eivO+8miRwcm9kIgppZiAoJHByb2QgLWluZSAidmlsaSIpIHsKICAgIFdyaXRlLUhvc3QgIiIKICAgIFdyaXRlLUhvc3QgIlvljbHpmqrkuK3mraJdIOWBtea4rOWIsOWYheaJi+apn+WUlOS/guWwj+exsyAxMVQgUHJvICh2aWxpKe+8geeCuuWFjeiuiuejmuW3sueri+WNs+WBnOatouOAgiIgLUZvcmVncm91bmRDb2xvciBSZWQKICAgIFdyaXRlLUhvc3QgIkZhc3Rib290IOWOn+Wni+WbnuWCs++8miRwcm9kT3V0IiAtRm9yZWdyb3VuZENvbG9yIERhcmtHcmF5CiAgICBQYXVzZS1FeGl0IDIKfQoKaWYgKCRDaGVja09ubHkpIHsKICAgIFdyaXRlLUhvc3QgIkNIRUNLX09OTFlfUEFTUzogcHJvZHVjdD12aWxpIiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuCiAgICBleGl0IDAKfQoKZnVuY3Rpb24gSW52b2tlLVN0ZXAoW3N0cmluZ10kbGFiZWwsIFtzdHJpbmdbXV0kZmJBcmdzKSB7CiAgICBXcml0ZS1Ib3N0ICRsYWJlbCAtRm9yZWdyb3VuZENvbG9yIEN5YW4KICAgICYgJGZiIEBmYkFyZ3MKICAgIGlmICgkTEFTVEVYSVRDT0RFIC1uZSAwKSB7CiAgICAgICAgV3JpdGUtSG9zdCAiIgogICAgICAgIFdyaXRlLUhvc3QgIlvpjK/oqqRdIOWIt+apn+mBjueoi+WHuuePvuWkseaVlyAoZXhpdD0kTEFTVEVYSVRDT0RFKe+8geiri+WUlOWlveaLlOe3mu+8jOaqouafpSBVU0Ig57eaL+mpheWLleW+jOWGjeippuOAgiIgLUZvcmVncm91bmRDb2xvciBSZWQKICAgICAgICBQYXVzZS1FeGl0IDEKICAgIH0KfQoKSW52b2tlLVN0ZXAgIlsyLzhdIOWIh+aPm+iHsyBTbG90IEEuLi4iIEAoInNldF9hY3RpdmUiLCAiYSIpCkludm9rZS1TdGVwICJbMy84XSDliLflhaUgdmJtZXRhX2EgKOmXnOmWiSBBVkIg5qCh6amXKS4uLiIgQCgiLS1kaXNhYmxlLXZlcml0eSIsICItLWRpc2FibGUtdmVyaWZpY2F0aW9uIiwgImZsYXNoIiwgInZibWV0YV9hIiwgKEpvaW4tUGF0aCAkaW1nRGlyICJ2Ym1ldGEuaW1nIikpCkludm9rZS1TdGVwICJbNC84XSDliLflhaUgdmJtZXRhX3N5c3RlbV9hICjpl5zplonns7vntbEgQVZCIOagoemplykuLi4iIEAoIi0tZGlzYWJsZS12ZXJpdHkiLCAiLS1kaXNhYmxlLXZlcmlmaWNhdGlvbiIsICJmbGFzaCIsICJ2Ym1ldGFfc3lzdGVtX2EiLCAoSm9pbi1QYXRoICRpbWdEaXIgInZibWV0YV9zeXN0ZW0uaW1nIikpCkludm9rZS1TdGVwICJbNS84XSDliLflhaUgZHRib19hLi4uIiBAKCJmbGFzaCIsICJkdGJvX2EiLCAoSm9pbi1QYXRoICRpbWdEaXIgImR0Ym8uaW1nIikpCkludm9rZS1TdGVwICJbNi84XSDliLflhaUgYm9vdF9hICg1LjQuMzAyICsgU3VraVNVIE5vdmEg5YWn5qC4KS4uLiIgQCgiZmxhc2giLCAiYm9vdF9hIiwgKEpvaW4tUGF0aCAkaW1nRGlyICJib290LmltZyIpKQpJbnZva2UtU3RlcCAiWzcvOF0g5Yi35YWlIHZlbmRvcl9ib290X2EuLi4iIEAoImZsYXNoIiwgInZlbmRvcl9ib290X2EiLCAoSm9pbi1QYXRoICRpbWdEaXIgInZlbmRvcl9ib290LmltZyIpKQpJbnZva2UtU3RlcCAiWzgvOF0g5Yi35YWlIHN1cGVyIOezu+e1seWIhuWNgCAo57SE6ZyAIDJ+NCDliIbpkJjvvIzljYPnpYjllJTlpb3mi5Tnt5rvvIEpLi4uIiBAKCJmbGFzaCIsICJzdXBlciIsIChKb2luLVBhdGggJGltZ0RpciAic3VwZXIuaW1nIikpCgppZiAoJE1vZGUgLWVxICJDbGVhbiIpIHsKICAgIFdyaXRlLUhvc3QgIuato+WcqOa4hemZpOeUqOaItuizh+aWmeS4puWIneWni+WMluWFqOaWsCBleHQ0IG1ldGFkYXRhICh1c2VyZGF0YSArIG1ldGFkYXRhKS4uLiIgLUZvcmVncm91bmRDb2xvciBDeWFuCiAgICBJbnZva2UtU3RlcCAi5riF6ZmkIHVzZXJkYXRhICjpppbmrKHplovmqZ/nlLHns7vntbHoh6rli5Xlu7rnq4vliqDlr4YgRjJGUykuLi4iIEAoImVyYXNlIiwgInVzZXJkYXRhIikKICAgICRta2UyZnMgPSBKb2luLVBhdGggJHB0RGlyICJta2UyZnMuZXhlIgogICAgJHRtcE1ldGEgPSBKb2luLVBhdGggJGVudjpURU1QICgidmlsaV9tZXRhZGF0YV9lbXB0eV8iICsgJFBJRCArICIuaW1nIikKICAgICRtZXRhT2sgPSAkZmFsc2UKICAgIGlmIChUZXN0LVBhdGggLUxpdGVyYWxQYXRoICRta2UyZnMpIHsKICAgICAgICB0cnkgewogICAgICAgICAgICBXcml0ZS1Ib3N0ICLlu7rnq4sgMTYgTWlCIOWFqOaWsCBleHQ0IG1ldGFkYXRhIOaYoOWDjy4uLiIgLUZvcmVncm91bmRDb2xvciBDeWFuCiAgICAgICAgICAgICRmcyA9IFtTeXN0ZW0uSU8uRmlsZV06OkNyZWF0ZSgkdG1wTWV0YSkKICAgICAgICAgICAgJGZzLlNldExlbmd0aCgxNjc3NzIxNikKICAgICAgICAgICAgJGZzLkRpc3Bvc2UoKQogICAgICAgICAgICAkZW52Ok1LRTJGU19DT05GSUcgPSBKb2luLVBhdGggJHB0RGlyICJta2UyZnMuY29uZiIKICAgICAgICAgICAgJiAkbWtlMmZzIC10IGV4dDQgLWIgNDA5NiAtRiAkdG1wTWV0YQogICAgICAgICAgICBpZiAoJExBU1RFWElUQ09ERSAtZXEgMCkgewogICAgICAgICAgICAgICAgSW52b2tlLVN0ZXAgIuWvq+WFpeWFqOaWsCBleHQ0IG1ldGFkYXRhLi4uIiBAKCJmbGFzaCIsICJtZXRhZGF0YSIsICR0bXBNZXRhKQogICAgICAgICAgICAgICAgJG1ldGFPayA9ICR0cnVlCiAgICAgICAgICAgIH0KICAgICAgICB9IGZpbmFsbHkgewogICAgICAgICAgICBSZW1vdmUtSXRlbSAtTGl0ZXJhbFBhdGggJHRtcE1ldGEgLUZvcmNlIC1FcnJvckFjdGlvbiBTaWxlbnRseUNvbnRpbnVlCiAgICAgICAgfQogICAgfQogICAgaWYgKC1ub3QgJG1ldGFPaykgewogICAgICAgIFdyaXRlLUhvc3QgIm1rZTJmcyDmnKrog73lu7rnq4vmmKDlg4/vvIzmlLnnlKggZXJhc2UgbWV0YWRhdGEuLi4iIC1Gb3JlZ3JvdW5kQ29sb3IgWWVsbG93CiAgICAgICAgSW52b2tlLVN0ZXAgIua4hemZpCBtZXRhZGF0YS4uLiIgQCgiZXJhc2UiLCAibWV0YWRhdGEiKQogICAgfQp9CgpJbnZva2UtU3RlcCAi5YWo6YOo5a6M5oiQ77yB5q2j5Zyo6Ieq5YuV6YeN5paw5ZWf5YuV5omL5qmfLi4uIiBAKCJyZWJvb3QiKQoKV3JpdGUtSG9zdCAiIgpXcml0ZS1Ib3N0ICI9PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09IiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuCldyaXRlLUhvc3QgIiAg5Yi35qmf5a6M5oiQ77yB5omL5qmf6aaW5qyh6ZaL5qmf57SE6ZyAIDN+NSDliIbpkJjvvIzoq4vogJDlv4PnrYnlgJnjgIIiIC1Gb3JlZ3JvdW5kQ29sb3IgR3JlZW4KV3JpdGUtSG9zdCAiICDpgLLlhaXmoYzpnaLlvozmnIPoh6rli5Xlronoo50gU3VraVNVIE5vdmEg5ZCMIEdvb2dsZSBQbGF5IOWVhuW6l+OAgiIgLUZvcmVncm91bmRDb2xvciBHcmVlbgpXcml0ZS1Ib3N0ICI9PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09IiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuClBhdXNlLUV4aXQgMAo='))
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
