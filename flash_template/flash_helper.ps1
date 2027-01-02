param(
    [ValidateSet("Clean", "Keep")]
    [string]$Mode = "Clean",
    [switch]$CheckOnly
)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$ptDir = Join-Path $PSScriptRoot "platform-tools"
$env:PATH = "$ptDir;$env:PATH"
$fb = Join-Path $ptDir "fastboot.exe"
$imgDir = Join-Path $PSScriptRoot "images"

function Pause-Exit([int]$code) {
    Write-Host ""
    if (-not $CheckOnly) {
        Read-Host "按 Enter 鍵關閉視窗" | Out-Null
    }
    exit $code
}

if (-not (Test-Path -LiteralPath $fb)) {
    Write-Host "[錯誤] 搵唔到 platform-tools\fastboot.exe，請確認已完整解壓縮！" -ForegroundColor Red
    Pause-Exit 1
}

$reqImgs = @("vbmeta.img", "vbmeta_system.img", "dtbo.img", "boot.img", "vendor_boot.img", "super.img")
foreach ($f in $reqImgs) {
    $fp = Join-Path $imgDir $f
    if (-not (Test-Path -LiteralPath $fp)) {
        Write-Host "[錯誤] 缺少刷機映像檔：images\$f" -ForegroundColor Red
        Pause-Exit 1
    }
    # FLASH-02: reject empty/truncated 0-byte images before touching the phone.
    if ((Get-Item -LiteralPath $fp).Length -le 0) {
        Write-Host "[錯誤] 映像檔為空 (0 bytes)：images\$f" -ForegroundColor Red
        Pause-Exit 1
    }
}

# FLASH-02: verify SHA-256 against BUILD_MANIFEST_SHA256.txt when bundled.
$manifestCandidates = @(
    (Join-Path $PSScriptRoot "BUILD_MANIFEST_SHA256.txt"),
    (Join-Path $imgDir "BUILD_MANIFEST_SHA256.txt")
)
$manifestPath = $manifestCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if ($manifestPath) {
    Write-Host "[預檢] 校驗映像檔 SHA-256 ($(Split-Path -Leaf $manifestPath))..." -ForegroundColor Cyan
    foreach ($line in Get-Content -LiteralPath $manifestPath) {
        $trim = $line.Trim()
        if (-not $trim -or $trim.StartsWith("#")) { continue }
        if ($trim -match '^([0-9a-fA-F]{64})\s+\*?(.+)$') {
            $expHash = $Matches[1].ToLowerInvariant()
            $relName = $Matches[2].Trim() -replace '/', '\'
            $targetPath = Join-Path $imgDir (Split-Path -Leaf $relName)
            if (Test-Path -LiteralPath $targetPath) {
                $gotHash = (Get-FileHash -LiteralPath $targetPath -Algorithm SHA256).Hash.ToLowerInvariant()
                if ($gotHash -ne $expHash) {
                    Write-Host "[錯誤] SHA-256 校驗失敗：images\$(Split-Path -Leaf $relName)" -ForegroundColor Red
                    Write-Host "  預期：$expHash" -ForegroundColor DarkGray
                    Write-Host "  實際：$gotHash" -ForegroundColor DarkGray
                    Pause-Exit 1
                }
                Write-Host "  OK: $(Split-Path -Leaf $relName)" -ForegroundColor Green
            }
        }
    }
}

if (-not $CheckOnly) {
    Write-Host "================================================================" -ForegroundColor Cyan
    if ($Mode -eq "Clean") {
        $Host.UI.RawUI.WindowTitle = "小米 11T Pro (vili) ColorOS 17 + SukiSU Nova 一鍵全新安裝"
        Write-Host "  小米 11T Pro (vili) ColorOS 17 + SukiSU Nova 一鍵全新安裝" -ForegroundColor Cyan
        Write-Host "  【警告】全新安裝會清空手機所有資料，請先備份相片同重要檔案！" -ForegroundColor Yellow
    } else {
        $Host.UI.RawUI.WindowTitle = "小米 11T Pro (vili) ColorOS 17 + SukiSU Nova 保留資料更新"
        Write-Host "  小米 11T Pro (vili) ColorOS 17 保留資料更新 (僅限同 ROM 升級)" -ForegroundColor Yellow
        Write-Host "  首次由 MIUI / HyperOS / AOSP 刷入請改用「全新安裝」！" -ForegroundColor Yellow
    }
    Write-Host "  【安全】本腳本絕唔會刷寫 bootloader / modem / persist / efs" -ForegroundColor Green
    Write-Host "================================================================" -ForegroundColor Cyan
    Write-Host ""
    Read-Host "確認手機已關機並長按「音量減 + 電源鍵」入 FASTBOOT，再插好 USB 線，按 Enter 開始刷機" | Out-Null
}

Write-Host ""
Write-Host "[1/8] 連接 FASTBOOT 手機並檢查機型是否為 vili (小米 11T Pro)..." -ForegroundColor Cyan
$prodOut = ((& $fb getvar product 2>&1 | ForEach-Object { "$_" }) -join "`n")
$prodExit = $LASTEXITCODE
# FLASH-03: verify fastboot command exit code immediately.
if ($prodExit -ne 0) {
    Write-Host ""
    Write-Host "[錯誤] fastboot getvar product 執行失敗 (exit=$prodExit)！請檢查 USB 連接同驅動。" -ForegroundColor Red
    Write-Host "Fastboot 原始回傳：$prodOut" -ForegroundColor DarkGray
    Pause-Exit 1
}
$prod = ""
if ($prodOut -match '(?m)^product:\s*(\S+)') {
    $prod = $Matches[1].Trim()
}
Write-Host "偵測到機型代碼：$prod"
if ($prod -ine "vili") {
    Write-Host ""
    Write-Host "[危險中止] 偵測到嘅手機唔係小米 11T Pro (vili)！為免變磚已立即停止。" -ForegroundColor Red
    Write-Host "Fastboot 原始回傳：$prodOut" -ForegroundColor DarkGray
    Pause-Exit 2
}

if ($CheckOnly) {
    Write-Host "CHECK_ONLY_PASS: product=vili" -ForegroundColor Green
    exit 0
}

function Invoke-Step([string]$label, [string[]]$fbArgs) {
    Write-Host $label -ForegroundColor Cyan
    & $fb @fbArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "[錯誤] 刷機過程出現失敗 (exit=$LASTEXITCODE)！請唔好拔線，檢查 USB 線/驅動後再試。" -ForegroundColor Red
        Pause-Exit 1
    }
}

Invoke-Step "[2/8] 切換至 Slot A..." @("set_active", "a")
Invoke-Step "[3/8] 刷入 vbmeta_a (關閉 AVB 校驗)..." @("--disable-verity", "--disable-verification", "flash", "vbmeta_a", (Join-Path $imgDir "vbmeta.img"))
Invoke-Step "[4/8] 刷入 vbmeta_system_a (關閉系統 AVB 校驗)..." @("--disable-verity", "--disable-verification", "flash", "vbmeta_system_a", (Join-Path $imgDir "vbmeta_system.img"))
Invoke-Step "[5/8] 刷入 dtbo_a..." @("flash", "dtbo_a", (Join-Path $imgDir "dtbo.img"))
Invoke-Step "[6/8] 刷入 boot_a (5.4.302 + SukiSU Nova 內核)..." @("flash", "boot_a", (Join-Path $imgDir "boot.img"))
Invoke-Step "[7/8] 刷入 vendor_boot_a..." @("flash", "vendor_boot_a", (Join-Path $imgDir "vendor_boot.img"))
Invoke-Step "[8/8] 刷入 super 系統分區 (約需 2~4 分鐘，千祈唔好拔線！)..." @("flash", "super", (Join-Path $imgDir "super.img"))

if ($Mode -eq "Clean") {
    Write-Host "正在清除用戶資料並初始化全新 ext4 metadata (userdata + metadata)..." -ForegroundColor Cyan
    Invoke-Step "清除 userdata (首次開機由系統自動建立加密 F2FS)..." @("erase", "userdata")
    $mke2fs = Join-Path $ptDir "mke2fs.exe"
    $tmpMeta = Join-Path $env:TEMP ("vili_metadata_empty_" + $PID + ".img")
    $metaOk = $false
    if (Test-Path -LiteralPath $mke2fs) {
        try {
            Write-Host "建立 16 MiB 全新 ext4 metadata 映像..." -ForegroundColor Cyan
            $fs = [System.IO.File]::Create($tmpMeta)
            $fs.SetLength(16777216)
            $fs.Dispose()
            $env:MKE2FS_CONFIG = Join-Path $ptDir "mke2fs.conf"
            & $mke2fs -t ext4 -b 4096 -F $tmpMeta
            if ($LASTEXITCODE -eq 0) {
                Invoke-Step "寫入全新 ext4 metadata..." @("flash", "metadata", $tmpMeta)
                $metaOk = $true
            }
        } finally {
            Remove-Item -LiteralPath $tmpMeta -Force -ErrorAction SilentlyContinue
        }
    }
    if (-not $metaOk) {
        Write-Host "mke2fs 未能建立映像，改用 erase metadata..." -ForegroundColor Yellow
        Invoke-Step "清除 metadata..." @("erase", "metadata")
    }
}

Invoke-Step "全部完成！正在自動重新啟動手機..." @("reboot")

Write-Host ""
Write-Host "================================================================" -ForegroundColor Green
Write-Host "  刷機完成！手機首次開機約需 3~5 分鐘，請耐心等候。" -ForegroundColor Green
Write-Host "  進入桌面後會自動安裝 SukiSU Nova 同 Google Play 商店。" -ForegroundColor Green
Write-Host "================================================================" -ForegroundColor Green
Pause-Exit 0
