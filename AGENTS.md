# AGENTS.md — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

跨 AI 工具（Antigravity / Codex 等）共用長期上下文規範。所有資訊均以本倉實際檔案為準。

## 1. 專案概覽

- **目標機型**：Xiaomi 11T Pro（Codename: `vili`，Model: `2107113SG`，SoC: SM8350 / `lahaina`，1080×2400 120Hz 平面螢幕、側邊電源鍵指紋）。
- **移植系統（Port ROM）**：OnePlus 13 `PJZ110_17.0.0.103(CN01)` ColorOS 17（Android 17 / SDK 37，見 `tools/download_donor.py`；8 個 `my_*` 動態分區摺疊入 `system`）。
- **底包（Base ROM）**：`vili` Infinity-X 4.2（SDK 37 `vendor` / `odm` / `vendor_dlkm` / `dtbo` / `vbmeta*`，由 GitHub Release `base-inputs-v1` 提供；精確底包版本號／建置日：待補）。
- **內核與 Root**：Kernel `5.4.302-qgki` + **SukiSU Nova**（`boot.img` header v4；內核原始碼倉：待補）。
- **關鍵內核／啟動 Patch**：
  - `tools/patch_boot_uname.py`：僅修改 `init_uts_ns.name.release`（`5.4.302-qgki` → `5.10.302-qgki`）通過 Android 17 `NetBpfLoad` 檢查，保留 `VERMAGIC_STRING` 兼容 5.4 模組。
  - `tools/patch_vendor_boot_v4.py`：移除邏輯分區 `fstab` 的 `avb*` 旗標並保持 DTB/bootconfig 位元不變；`build-rom.yml` 另於 `vendor_boot.img` cmdline 附加 `printk.devkmsg=on`。
  - 啟動診斷工具：`tools/init_klog.c`、`tools/wrap_boot_klog.py`。

## 2. 目錄結構說明

- `.github/workflows/build-rom.yml`：主 CI 建置工作流（`incremental` / `cache_baseline` / `full_rebuild`、`publish_release` 打包一鍵刷機包）。
- `.github/workflows/diag-vili.yml`：只讀雲端稽核工作流（掛載 `built-baseline-v1` 並以 `baksmali-3.0.5.jar` 追蹤 smali/資源/init）。
- `tools/build_rom.sh`：Linux root 主建置腳本（掛載 EROFS、摺疊 `my_*`、收割 `Aperture`/預載 `SukiSU`/`Phonesky`、去膨脹並保留 `KeKeMarket`、執行全部補丁與 RRO 編譯、修補 build.prop/XML/SELinux、`verify_rom_offline.py`、`secilc` 驗證、`mkfs.erofs`、`lpmake` 輸出 Virtual A/B sparse `super.img`）。
- `tools/verify_rom_offline.py`：離線門檻驗證（全分區 `security.selinux` xattr、無殘留 preopt/`.fsv_meta`、重驗所有 `--check`、`property_contexts`、`product_file_contexts`、RRO/props/XML/`KeKeMarket`/`ro.logd.size=8M`）。
- `tools/dexmethod.py`：依 `Class + method + proto` 精準定位並原地修補 DEX bytecode（重算 SHA-1/Adler32，維持未壓縮 DEX 4-byte 對齊）。
- **框架 DEX 補丁**：
  - `tools/patch_oplus_services.py`：`oplus-services.jar`（`IEngineer`、`getPsyBatteryNotify`、側邊指紋 `getEnrollmentTotalTimes -> -1`、`OplusSideFingerprint`）。
  - `tools/patch_services_soundtrigger.py`：`services.jar`（`SoundTriggerModule.attachToHal`、`HidlToAidlSessionAdapter.sendFingerprintCmd`）。
  - `tools/patch_oplus_telephony.py`：`oplus-telephony-common.jar`（`getSignalStrengthLevel` + `OplusServiceStateTrackerImpl.onSignalStrengthResultExt` 繞過 `OplusSignalSmooth`）。
- **原生 ELF / Vendor HAL 補丁**：
  - `tools/patch_vili_vendor_hals.py`：`vendor` 嘅 `composer-service`（HWC2.4 generic metadata + alpha clamp）與 `audio.primary.*.so`（短接 `ultrasound_extn_set_parameters`）。
  - `tools/patch_sf_waits.py`、`tools/patch_qspm_waits.py`、`tools/patch_oplus_perf_waits.py`：移除 `surfaceflinger`、QSPM 及 32/64-bit `OplusPerformanceController::initHal` 5 秒 HAL 阻塞等待。
- **其餘建置工具**：`tools/download_donor.py`、`tools/oplus-ota`、`tools/extract_local_payload.py`、`tools/build_vili_overlay.py`、`tools/filter_cil_rules.py`、`tools/propctx_check.py`、`tools/patch_vbmeta_disable.py`。
- `init/zz_vili_port.rc`：安裝至 `/product/etc/init/zz_vili_port.rc`（提早啟動 `boot-qti`/`keymaster`/`gatekeeper`、bind-mount 小米 `audio_policy_configuration.xml`、建立 `/mnt/vendor/my_*` 軟連結、設定側邊指紋與感應器屬性）。
- `overlays/`：`ViliFrameworkOverlay`（`android`：102px 狀態列、73px R 角、120Hz、亮度曲線、側邊指紋座標、ColorModes）與 `ViliOplusFrameworkOverlay`（`oplus`：關閉軟體圓角遮罩）。
- `sepolicy/`：`vili_sepolicy.cil`（經 `filter_cil_rules.py` 過濾後附加至 `product_sepolicy.cil`）與 `vili_product_file_contexts`（`/dev/ion`、`/dev/socket/oplus_dnsproxyd`）。
- `flash_template/`：Windows（`*.bat` + `flash_helper.ps1`）與 Linux/macOS（`Flash_Linux_macOS.sh`）一鍵刷機模板。

## 3. 建置、打包與測試指令

- **觸發 Option B 增量 CI（預設首選，僅重建有改動的分區並發布 `dev-test-v1`）**：
  ```powershell
  gh workflow run build-rom.yml -f mode=incremental -f targets=system,system_ext,product -f build_super=true -f publish_release=false
  ```
- **刷新快取底線／正式發布／雲端稽核**：
  - 刷新快取：`gh workflow run build-rom.yml -f mode=cache_baseline -f build_super=true -f publish_release=false`
  - 正式發布 `v1.0.0`：`gh workflow run build-rom.yml -f mode=incremental -f targets=system,system_ext,product,vendor -f build_super=true -f publish_release=true`
  - 雲端 Smali 稽核：`gh workflow run diag-vili.yml`
- **Linux root 本地建置**：
  ```bash
  sudo bash tools/build_rom.sh <work_dir> <repo_root> <android_jar> \
    [--targets system,system_ext,product,vendor] [--prev-imgs <dir>] [--skip-super]
  ```
- **本地驗證與 DEX/ELF 測試（每次 `git push` 前必做）**：
  - 語法檢查：`python -m py_compile tools/*.py`
  - 補丁單元測試（在暫存副本上測試 apply 與 `--check`）：
    `python tools/patch_oplus_services.py --check <oplus-services.jar>`
    `python tools/patch_oplus_telephony.py --check <oplus-telephony-common.jar>`
    `python tools/patch_vili_vendor_hals.py --check <vendor_dir>`
  - DEX 檢視／反編譯：本專案不經完整 apktool 回編譯，改用 `python tools/dexmethod.py show <jar> <Lpkg/Class;> <method> [<proto>]` 檢查與原地修補；完整 smali 參考 `diag-vili.yml` 使用 `baksmali-3.0.5.jar`（本地 `apktool` 流程：待補）。RRO 由 `tools/build_vili_overlay.py` 呼叫 `aapt2` + `zipalign` + `apksigner` 編譯。
- **實機刷機測試**：保留資料髒刷只執行 `fastboot flash super <super.img>` + `fastboot reboot`；完整安裝用 `flash_template/flash_helper.ps1 -Mode Clean|Keep`（自動檢查 `product=vili`）。

## 4. 修改紅線與約束（Constraints）

- **禁刷高危分區**：絕不刷寫或清除 `xbl`、`abl`、`tz`、`hyp`、`aop`、`modem`、`devcfg`、`qupfw`、`persist`、`efs`。測試髒刷禁止 `-w`，未經用戶明確同意禁止 `pm clear` 或清空資料。
- **SELinux 紅線**：嚴禁授予 `radio` 存取 `vendor_hal_factory_aidlservice` 或 `default_android_service`（見 `sepolicy/vili_sepolicy.cil`）。所有 SELinux 修改必須通過 `secilc -c 31/32/33` 與 `propctx_check.py`。
- **檔案權限、xattr 與 preopt**：修補系統檔與 `vendor` ELF 必須原地覆寫（`r+b`/`r+`）以保留 `security.selinux` xattr（`vendor` 另強制核對 `security.capability` 總數一致）；凡修改 `.jar`/ELF 必須刪除對應 `oat/*`（`.odex/.vdex/.art`）與 `.fsv_meta`。
- **Super 預算與啟動順序**：`SUPER_DEV_SIZE=9126805504`，邏輯總和上限 `MAX_LOGICAL_TOTAL=9105000000`（sparse magic `0xED26FF3A`）。不可破壞 `system/etc/init/hw/init.rc` 中 `class_start core` 先於 `class_start hal`；`init/zz_vili_port.rc` 禁止啟用 `class_start early_hal`；不可移除 `/mnt/vendor/my_*` 軟連結與 `system/my_stock/priv-app/KeKeMarket`。
- **換行符與 Shell 規範**：依 `.gitattributes`，`.sh/.py/.cil/.rc/.xml/.yml` 強制 **LF**（零 `\r`）；僅 `.bat/.cmd` 用 **CRLF**。Windows 環境為 PowerShell 5.1，禁止使用 `&&`/`||`。
- **Release 門檻**：實機全部功能驗證通過前，禁止移除 `README.md` 的 WIP 警告或將未完成構建覆寫至公開 `v1.0.0`。

## 5. AI 協作與省配額規範

- **長 Log 先過濾再讀**：讀取 `logcat`、`dmesg`、`dumpsys` 或 CI 編譯日誌前，必須先以 `Select-String` / `grep` / `tail` / Python 過濾關鍵錯誤（如 `FATAL`、`AndroidRuntime`、`backtrace`、`avc: denied`、`FAIL`、`ERROR`），**禁止整份直接讀入上下文**。
- **任務交接同步 `HANDOFF.md`**：每次完成階段性修改、重大排查或準備切換 AI 工具前，必須主動建立／更新根目錄 `HANDOFF.md`，精簡記錄：當前進度與實機狀態、已改檔案與 commit、剩餘報錯與證據、下一步行動。
- **實機與 CI 節制**：重啟手機或進入 FASTBOOT 前先提示用戶確認；除非底層結構大改，禁止隨意執行 `full_rebuild`。
