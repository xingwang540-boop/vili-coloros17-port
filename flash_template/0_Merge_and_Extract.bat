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
$parts = @('00','01','02','03') | ForEach-Object { Join-Path $dir ('ColorOS17-vili-SukiSU-v1.0.tar.zst.part-' + $_) }
foreach ($fp in $parts) {
    if (-not (Test-Path -LiteralPath $fp)) {
        Write-Host ('[ERROR] Missing part file: ' + (Split-Path $fp -Leaf)) -ForegroundColor Red
        Write-Host 'Please download part-00 through part-03 into this same folder!' -ForegroundColor Yellow
        Read-Host 'Press Enter to exit' | Out-Null
        exit 1
    }
}
$sysTar = Join-Path $env:SystemRoot 'System32\tar.exe'
if (-not (Test-Path -LiteralPath $sysTar)) {
    Write-Host '[ERROR] Built-in Windows System32\tar.exe not found (Windows 10/11 required).' -ForegroundColor Red
    Read-Host 'Press Enter to exit' | Out-Null
    exit 1
}
Write-Host '[1/3] Merging 4 parts and extracting ROM (1-2 minutes)...' -ForegroundColor Cyan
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
[System.IO.File]::WriteAllBytes((Join-Path $pkg 'flash_helper.ps1'), [Convert]::FromBase64String('77u/cGFyYW0oDQogICAgW1ZhbGlkYXRlU2V0KCJDbGVhbiIsICJLZWVwIildDQogICAgW3N0cmluZ10kTW9kZSA9ICJDbGVhbiIsDQogICAgW3N3aXRjaF0kQ2hlY2tPbmx5DQopDQoNCiRFcnJvckFjdGlvblByZWZlcmVuY2UgPSAiQ29udGludWUiDQpbQ29uc29sZV06Ok91dHB1dEVuY29kaW5nID0gW1N5c3RlbS5UZXh0LkVuY29kaW5nXTo6VVRGOA0KJE91dHB1dEVuY29kaW5nID0gW1N5c3RlbS5UZXh0LkVuY29kaW5nXTo6VVRGOA0KDQokcHREaXIgPSBKb2luLVBhdGggJFBTU2NyaXB0Um9vdCAicGxhdGZvcm0tdG9vbHMiDQokZW52OlBBVEggPSAiJHB0RGlyOyRlbnY6UEFUSCINCiRmYiA9IEpvaW4tUGF0aCAkcHREaXIgImZhc3Rib290LmV4ZSINCiRpbWdEaXIgPSBKb2luLVBhdGggJFBTU2NyaXB0Um9vdCAiaW1hZ2VzIg0KDQpmdW5jdGlvbiBQYXVzZS1FeGl0KFtpbnRdJGNvZGUpIHsNCiAgICBXcml0ZS1Ib3N0ICIiDQogICAgaWYgKC1ub3QgJENoZWNrT25seSkgew0KICAgICAgICBSZWFkLUhvc3QgIuaMiSBFbnRlciDpjbXpl5zplonoppbnqpciIHwgT3V0LU51bGwNCiAgICB9DQogICAgZXhpdCAkY29kZQ0KfQ0KDQppZiAoLW5vdCAoVGVzdC1QYXRoIC1MaXRlcmFsUGF0aCAkZmIpKSB7DQogICAgV3JpdGUtSG9zdCAiW+mMr+iqpF0g5pC15ZSU5YiwIHBsYXRmb3JtLXRvb2xzXGZhc3Rib290LmV4Ze+8jOiri+eiuuiqjeW3suWujOaVtOino+Wjk+e4ru+8gSIgLUZvcmVncm91bmRDb2xvciBSZWQNCiAgICBQYXVzZS1FeGl0IDENCn0NCg0KJHJlcUltZ3MgPSBAKCJ2Ym1ldGEuaW1nIiwgInZibWV0YV9zeXN0ZW0uaW1nIiwgImR0Ym8uaW1nIiwgImJvb3QuaW1nIiwgInZlbmRvcl9ib290LmltZyIsICJzdXBlci5pbWciKQ0KZm9yZWFjaCAoJGYgaW4gJHJlcUltZ3MpIHsNCiAgICAkZnAgPSBKb2luLVBhdGggJGltZ0RpciAkZg0KICAgIGlmICgtbm90IChUZXN0LVBhdGggLUxpdGVyYWxQYXRoICRmcCkpIHsNCiAgICAgICAgV3JpdGUtSG9zdCAiW+mMr+iqpF0g57y65bCR5Yi35qmf5pig5YOP5qqU77yaaW1hZ2VzXCRmIiAtRm9yZWdyb3VuZENvbG9yIFJlZA0KICAgICAgICBQYXVzZS1FeGl0IDENCiAgICB9DQp9DQoNCmlmICgtbm90ICRDaGVja09ubHkpIHsNCiAgICBXcml0ZS1Ib3N0ICI9PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09IiAtRm9yZWdyb3VuZENvbG9yIEN5YW4NCiAgICBpZiAoJE1vZGUgLWVxICJDbGVhbiIpIHsNCiAgICAgICAgJEhvc3QuVUkuUmF3VUkuV2luZG93VGl0bGUgPSAi5bCP57GzIDExVCBQcm8gKHZpbGkpIENvbG9yT1MgMTcgKyBTdWtpU1UgTm92YSDkuIDpjbXlhajmlrDlronoo50iDQogICAgICAgIFdyaXRlLUhvc3QgIiAg5bCP57GzIDExVCBQcm8gKHZpbGkpIENvbG9yT1MgMTcgKyBTdWtpU1UgTm92YSDkuIDpjbXlhajmlrDlronoo50iIC1Gb3JlZ3JvdW5kQ29sb3IgQ3lhbg0KICAgICAgICBXcml0ZS1Ib3N0ICIgIOOAkOitpuWRiuOAkeWFqOaWsOWuieijneacg+a4heepuuaJi+apn+aJgOacieizh+aWme+8jOiri+WFiOWCmeS7veebuOeJh+WQjOmHjeimgeaqlOahiO+8gSIgLUZvcmVncm91bmRDb2xvciBZZWxsb3cNCiAgICB9IGVsc2Ugew0KICAgICAgICAkSG9zdC5VSS5SYXdVSS5XaW5kb3dUaXRsZSA9ICLlsI/nsbMgMTFUIFBybyAodmlsaSkgQ29sb3JPUyAxNyArIFN1a2lTVSBOb3ZhIOS/neeVmeizh+aWmeabtOaWsCINCiAgICAgICAgV3JpdGUtSG9zdCAiICDlsI/nsbMgMTFUIFBybyAodmlsaSkgQ29sb3JPUyAxNyDkv53nlZnos4fmlpnmm7TmlrAgKOWDhemZkOWQjCBST00g5Y2H57SaKSIgLUZvcmVncm91bmRDb2xvciBZZWxsb3cNCiAgICAgICAgV3JpdGUtSG9zdCAiICDpppbmrKHnlLEgTUlVSSAvIEh5cGVyT1MgLyBBT1NQIOWIt+WFpeiri+aUueeUqOOAjOWFqOaWsOWuieijneOAje+8gSIgLUZvcmVncm91bmRDb2xvciBZZWxsb3cNCiAgICB9DQogICAgV3JpdGUtSG9zdCAiICDjgJDlronlhajjgJHmnKzohbPmnKzntZXllJTmnIPliLflr6sgYm9vdGxvYWRlciAvIG1vZGVtIC8gcGVyc2lzdCAvIGVmcyIgLUZvcmVncm91bmRDb2xvciBHcmVlbg0KICAgIFdyaXRlLUhvc3QgIj09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT0iIC1Gb3JlZ3JvdW5kQ29sb3IgQ3lhbg0KICAgIFdyaXRlLUhvc3QgIiINCiAgICBSZWFkLUhvc3QgIueiuuiqjeaJi+apn+W3sumXnOapn+S4pumVt+aMieOAjOmfs+mHj+a4myArIOmbu+a6kOmNteOAjeWFpSBGQVNUQk9PVO+8jOWGjeaPkuWlvSBVU0Ig57ea77yM5oyJIEVudGVyIOmWi+Wni+WIt+apnyIgfCBPdXQtTnVsbA0KfQ0KDQpXcml0ZS1Ib3N0ICIiDQpXcml0ZS1Ib3N0ICJbMS84XSDpgKPmjqUgRkFTVEJPT1Qg5omL5qmf5Lim5qqi5p+l5qmf5Z6L5piv5ZCm54K6IHZpbGkgKOWwj+exsyAxMVQgUHJvKS4uLiIgLUZvcmVncm91bmRDb2xvciBDeWFuDQokcHJvZE91dCA9ICgoJiAkZmIgZ2V0dmFyIHByb2R1Y3QgMj4mMSB8IEZvckVhY2gtT2JqZWN0IHsgIiRfIiB9KSAtam9pbiAiYG4iKQ0KJHByb2QgPSAiIg0KaWYgKCRwcm9kT3V0IC1tYXRjaCAnKD9tKV5wcm9kdWN0OlxzKihcUyspJykgew0KICAgICRwcm9kID0gJE1hdGNoZXNbMV0uVHJpbSgpDQp9DQpXcml0ZS1Ib3N0ICLlgbXmuKzliLDmqZ/lnovku6PnorzvvJokcHJvZCINCmlmICgkcHJvZCAtaW5lICJ2aWxpIikgew0KICAgIFdyaXRlLUhvc3QgIiINCiAgICBXcml0ZS1Ib3N0ICJb5Y2x6Zqq5Lit5q2iXSDlgbXmuKzliLDlmIXmiYvmqZ/llJTkv4LlsI/nsbMgMTFUIFBybyAodmlsaSnvvIHngrrlhY3ororno5rlt7Lnq4vljbPlgZzmraLjgIIiIC1Gb3JlZ3JvdW5kQ29sb3IgUmVkDQogICAgV3JpdGUtSG9zdCAiRmFzdGJvb3Qg5Y6f5aeL5Zue5YKz77yaJHByb2RPdXQiIC1Gb3JlZ3JvdW5kQ29sb3IgRGFya0dyYXkNCiAgICBQYXVzZS1FeGl0IDINCn0NCg0KaWYgKCRDaGVja09ubHkpIHsNCiAgICBXcml0ZS1Ib3N0ICJDSEVDS19PTkxZX1BBU1M6IHByb2R1Y3Q9dmlsaSIgLUZvcmVncm91bmRDb2xvciBHcmVlbg0KICAgIGV4aXQgMA0KfQ0KDQpmdW5jdGlvbiBJbnZva2UtU3RlcChbc3RyaW5nXSRsYWJlbCwgW3N0cmluZ1tdXSRmYkFyZ3MpIHsNCiAgICBXcml0ZS1Ib3N0ICRsYWJlbCAtRm9yZWdyb3VuZENvbG9yIEN5YW4NCiAgICAmICRmYiBAZmJBcmdzDQogICAgaWYgKCRMQVNURVhJVENPREUgLW5lIDApIHsNCiAgICAgICAgV3JpdGUtSG9zdCAiIg0KICAgICAgICBXcml0ZS1Ib3N0ICJb6Yyv6KqkXSDliLfmqZ/pgY7nqIvlh7rnj77lpLHmlZcgKGV4aXQ9JExBU1RFWElUQ09ERSnvvIHoq4vllJTlpb3mi5Tnt5rvvIzmqqLmn6UgVVNCIOe3mi/pqYXli5Xlvozlho3oqabjgIIiIC1Gb3JlZ3JvdW5kQ29sb3IgUmVkDQogICAgICAgIFBhdXNlLUV4aXQgMQ0KICAgIH0NCn0NCg0KSW52b2tlLVN0ZXAgIlsyLzhdIOWIh+aPm+iHsyBTbG90IEEuLi4iIEAoInNldF9hY3RpdmUiLCAiYSIpDQpJbnZva2UtU3RlcCAiWzMvOF0g5Yi35YWlIHZibWV0YV9hICjpl5zplokgQVZCIOagoemplykuLi4iIEAoIi0tZGlzYWJsZS12ZXJpdHkiLCAiLS1kaXNhYmxlLXZlcmlmaWNhdGlvbiIsICJmbGFzaCIsICJ2Ym1ldGFfYSIsIChKb2luLVBhdGggJGltZ0RpciAidmJtZXRhLmltZyIpKQ0KSW52b2tlLVN0ZXAgIls0LzhdIOWIt+WFpSB2Ym1ldGFfc3lzdGVtX2EgKOmXnOmWieezu+e1sSBBVkIg5qCh6amXKS4uLiIgQCgiLS1kaXNhYmxlLXZlcml0eSIsICItLWRpc2FibGUtdmVyaWZpY2F0aW9uIiwgImZsYXNoIiwgInZibWV0YV9zeXN0ZW1fYSIsIChKb2luLVBhdGggJGltZ0RpciAidmJtZXRhX3N5c3RlbS5pbWciKSkNCkludm9rZS1TdGVwICJbNS84XSDliLflhaUgZHRib19hLi4uIiBAKCJmbGFzaCIsICJkdGJvX2EiLCAoSm9pbi1QYXRoICRpbWdEaXIgImR0Ym8uaW1nIikpDQpJbnZva2UtU3RlcCAiWzYvOF0g5Yi35YWlIGJvb3RfYSAoNS40LjMwMiArIFN1a2lTVSBOb3ZhIOWFp+aguCkuLi4iIEAoImZsYXNoIiwgImJvb3RfYSIsIChKb2luLVBhdGggJGltZ0RpciAiYm9vdC5pbWciKSkNCkludm9rZS1TdGVwICJbNy84XSDliLflhaUgdmVuZG9yX2Jvb3RfYS4uLiIgQCgiZmxhc2giLCAidmVuZG9yX2Jvb3RfYSIsIChKb2luLVBhdGggJGltZ0RpciAidmVuZG9yX2Jvb3QuaW1nIikpDQpJbnZva2UtU3RlcCAiWzgvOF0g5Yi35YWlIHN1cGVyIOezu+e1seWIhuWNgCAo57SE6ZyAIDJ+NCDliIbpkJjvvIzljYPnpYjllJTlpb3mi5Tnt5rvvIEpLi4uIiBAKCJmbGFzaCIsICJzdXBlciIsIChKb2luLVBhdGggJGltZ0RpciAic3VwZXIuaW1nIikpDQoNCmlmICgkTW9kZSAtZXEgIkNsZWFuIikgew0KICAgIFdyaXRlLUhvc3QgIuato+WcqOa4hemZpOeUqOaItuizh+aWmeS4puWIneWni+WMluWFqOaWsCBleHQ0IG1ldGFkYXRhICh1c2VyZGF0YSArIG1ldGFkYXRhKS4uLiIgLUZvcmVncm91bmRDb2xvciBDeWFuDQogICAgSW52b2tlLVN0ZXAgIua4hemZpCB1c2VyZGF0YSAo6aaW5qyh6ZaL5qmf55Sx57O757Wx6Ieq5YuV5bu656uL5Yqg5a+GIEYyRlMpLi4uIiBAKCJlcmFzZSIsICJ1c2VyZGF0YSIpDQogICAgJG1rZTJmcyA9IEpvaW4tUGF0aCAkcHREaXIgIm1rZTJmcy5leGUiDQogICAgJHRtcE1ldGEgPSBKb2luLVBhdGggJGVudjpURU1QICgidmlsaV9tZXRhZGF0YV9lbXB0eV8iICsgJFBJRCArICIuaW1nIikNCiAgICAkbWV0YU9rID0gJGZhbHNlDQogICAgaWYgKFRlc3QtUGF0aCAtTGl0ZXJhbFBhdGggJG1rZTJmcykgew0KICAgICAgICB0cnkgew0KICAgICAgICAgICAgV3JpdGUtSG9zdCAi5bu656uLIDE2IE1pQiDlhajmlrAgZXh0NCBtZXRhZGF0YSDmmKDlg48uLi4iIC1Gb3JlZ3JvdW5kQ29sb3IgQ3lhbg0KICAgICAgICAgICAgJGZzID0gW1N5c3RlbS5JTy5GaWxlXTo6Q3JlYXRlKCR0bXBNZXRhKQ0KICAgICAgICAgICAgJGZzLlNldExlbmd0aCgxNjc3NzIxNikNCiAgICAgICAgICAgICRmcy5EaXNwb3NlKCkNCiAgICAgICAgICAgICRlbnY6TUtFMkZTX0NPTkZJRyA9IEpvaW4tUGF0aCAkcHREaXIgIm1rZTJmcy5jb25mIg0KICAgICAgICAgICAgJiAkbWtlMmZzIC10IGV4dDQgLWIgNDA5NiAtRiAkdG1wTWV0YQ0KICAgICAgICAgICAgaWYgKCRMQVNURVhJVENPREUgLWVxIDApIHsNCiAgICAgICAgICAgICAgICBJbnZva2UtU3RlcCAi5a+r5YWl5YWo5pawIGV4dDQgbWV0YWRhdGEuLi4iIEAoImZsYXNoIiwgIm1ldGFkYXRhIiwgJHRtcE1ldGEpDQogICAgICAgICAgICAgICAgJG1ldGFPayA9ICR0cnVlDQogICAgICAgICAgICB9DQogICAgICAgIH0gZmluYWxseSB7DQogICAgICAgICAgICBSZW1vdmUtSXRlbSAtTGl0ZXJhbFBhdGggJHRtcE1ldGEgLUZvcmNlIC1FcnJvckFjdGlvbiBTaWxlbnRseUNvbnRpbnVlDQogICAgICAgIH0NCiAgICB9DQogICAgaWYgKC1ub3QgJG1ldGFPaykgew0KICAgICAgICBXcml0ZS1Ib3N0ICJta2UyZnMg5pyq6IO95bu656uL5pig5YOP77yM5pS555SoIGVyYXNlIG1ldGFkYXRhLi4uIiAtRm9yZWdyb3VuZENvbG9yIFllbGxvdw0KICAgICAgICBJbnZva2UtU3RlcCAi5riF6ZmkIG1ldGFkYXRhLi4uIiBAKCJlcmFzZSIsICJtZXRhZGF0YSIpDQogICAgfQ0KfQ0KDQpJbnZva2UtU3RlcCAi5YWo6YOo5a6M5oiQ77yB5q2j5Zyo6Ieq5YuV6YeN5paw5ZWf5YuV5omL5qmfLi4uIiBAKCJyZWJvb3QiKQ0KDQpXcml0ZS1Ib3N0ICIiDQpXcml0ZS1Ib3N0ICI9PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09IiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuDQpXcml0ZS1Ib3N0ICIgIOWIt+apn+WujOaIkO+8geaJi+apn+mmluasoemWi+apn+e0hOmcgCAzfjUg5YiG6ZCY77yM6KuL6ICQ5b+D562J5YCZ44CCIiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuDQpXcml0ZS1Ib3N0ICIgIOmAsuWFpeahjOmdouW+jOacg+iHquWLleWuieijnSBTdWtpU1UgTm92YSDlkIwgR29vZ2xlIFBsYXkg5ZWG5bqX44CCIiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuDQpXcml0ZS1Ib3N0ICI9PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09IiAtRm9yZWdyb3VuZENvbG9yIEdyZWVuDQpQYXVzZS1FeGl0IDANCg=='))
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
