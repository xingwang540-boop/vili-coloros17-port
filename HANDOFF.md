# HANDOFF.md — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

> 更新於 2027-01-02 20:30 HKT。**Fix 8 Final v2（`5c2fd09`，[CI Run 53292592837](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53292592837)）已成功髒刷上實機 `c543703f` 並完成開機唯讀基線驗證**！`uid=0(root)`、`Enforcing`、`DarkMode_BackgroundMaxL_System=8.0`、CNE/`traced`/指紋/Codec2=4/AOD/`tcs3701` 全部在線，`DmtpClient` `radio` dmesg AVC 歸 `0`、`TheiaUtil` 喚醒 NPE 與 `OplusBatteryService` 風暴大幅清零，7/7 `del-app` 全部就位（待用戶授權補裝與重標商店 DE）。

## Fix 8 Final v2 實機上機記錄（已驗證開機）

- **Hotfix `5c2fd09`**：修補首版 Fix 8 Final（`96b0706`）中 Patch #6/#7 只蓋寫 2 bytes 遺留 `0300` (`move/16 v14, v99`) 引發 `PowerManagerService` `VerifyError` 的問題，改為完整 4-byte `0e000000`（`return-void; nop`）並加入 Dalvik 指令邊界校驗器。
- **CI 與成品**：[CI Run 53292592837](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53292592837) **SUCCESS**（30m57s），`BUILD_REVISION.txt` = `source_rev=5c2fd09b06fb92fc4f882215fe031f85e81bd8c7`。本機 `C:\Users\Andy\.gemini\antigravity\brain\6e12d7ff-e8e8-4016-bd7c-cac779735c53\scratch\vili-fix8-final-v2\super.img`（`7,908,359,228 B`，SHA-256 `8cda5ad99759731953b3601064e56282fa26041386f30c754a18b37d59b6b689`，sparse `0xed26ff3a`，238 chunks，餘量 `1,141.0 MiB`）。
- **實機開機唯讀驗收（`c543703f`，開機 5 分鐘）**：
  - **核心穩定 PASS**：`uid=0(root)`、`Enforcing`、`init.svc.traced=running`、CNE PID `3861` (`10119`)、`debug.stagefright.ccodec=4`（26 條 `c2.qti.*`）、`mDefaultDozeBrightness=0.062992126`、`FingerprintProvider/defaultHIDL` `HAL deaths: 0`、SIM1 `IN_SERVICE`（`isNrAvailable=true`）、0 新 tombstone、0 新 ANR。
  - **Fix 7 核心生態即時生效 PASS**：`com.oplus.romupdate`（`RomUpdate`）、`com.heytap.vip`（`KeKeUserCenter`）、`com.nearme.instant.card`（`CardService`）、`com.heytap.market` 全部已註冊；7/7 `del-app` APK 全部於 `/my_stock/del-app/` 就位（0/7 已裝於 user 0，待用戶授權補裝）。
  - **TASK-9（`DmtpClient` `radio` AVC）實機 PASS**：原本 15,989× → **dmesg `0` 筆**、`DmtpClient` 僅 1 筆啟動記錄。
  - **TASK-B / F（`OplusBatteryService` & `TheiaUtil` NPE）實機大幅清零 PASS**：`getIChargerService fail` 由 20,760× → 僅 1 筆（末 2000 行）；`wirelessEnable is null` 僅 1 筆；`ProjectManager` NPE 由 165×/8k 行 → 僅 1 筆（末 2000 行）。
  - **TASK-E（`tcs3701` 自動亮度）實機活躍**：`0x33`/`0x34` 正常枚舉，`realTimeLux=136.0 finalLux=125.0`，`AutomaticBrightnessStrategy` 已由 `4570.802 -> 3873.9636` 動態調光（待用戶亮屏暗→亮→暗三輪目視確認）。
  - **TASK-C（商店 DE 標籤待授權修復）**：`fix_market_de_selinux.py --check` 確認 12/12 舊標籤，貢獻全機 98.5% 剩餘 AVC（651× search + 76× getattr）與 96× `SharedPreferencesImpl` 報錯，待用戶授權執行 `--apply --confirm-relabel-market-de`。
  - **實機發現留待 Fix 9 的 2 項殘餘**：
    1. **TASK-1（Contacts `preInflate` `StackOverflowError`）**：`DarkMode_BackgroundMaxL_System=8.0` 已成功寫入，但 `20:28:50` / `20:29:02` `com.android.contacts` 仍出現 `StackOverflowError` → 尚有其他鍵值或 `lq6.c()` 取值分支未覆蓋，列為 Fix 9 跟進。
    2. **TASK-D（`AEC.AudioxService` 3 秒重建 `41f6c0f4-...`）**：保留 `audioeffect_support` 並註解 `audiox_support`/`effect.combined` 後，`AudioxService` 仍每 3 秒重建 `AudioxEffect`（末 2000 行 14 次），主因 `BootCompletedReceiver` 亦直接讀取 `ro.oplus.audio.effect.type=audiox_merge`，列為 Fix 9 跟進。

## Fix 8 Final 額外整合（基於 Fix 8 `6089d3d`）

- **`aaabf0a`（TASK-A，補裝工具）**：修正 `tools/install_delapps_dirty.py` 兩個套件名（`Melody` → `com.oplus.melody`、`OplusDocumentsReader` → `andes.oplus.documentsreader`），新增純 Python AXML `AndroidManifest.xml` 解析器（免 `aapt2`）、`--check`/`--install` 共用解析、拒絕盲裝及安裝後複查 user 0；新增 `tools/test_install_delapps_dirty.py`（7/7 PASS）。
- **`7ef4305` / `cce1179`（TASK-B / TASK-F，電池與 Theia 風暴）**：`tools/patch_oplus_services.py` 新增第 6、7 號補丁——`OplusBatteryService.getDataFromHalByOldInterface(J)V` → `return-void`（消除每次廣播 18× 無效 Oplus `ICharger` 輪詢）及 `TheiaUtil.notePowerkeyProcessStagePoint(Ljava/lang/String;)V` → `return-void`（消除 165×/8k 行 `ProjectManager` NPE 堆疊風暴）；新增唯讀 `tools/check_battery_health.py`（明示 `batteryStateOfHealth=0` 為不可用、容量比為非原廠估算並警示 `charge_counter == charge_full`）。
- **`ea34233`（TASK-C，商店 DE 標籤）**：新增 `tools/fix_market_de_selinux.py`（`--check` 實核 `12/12` 不符：`DE_DIR` + 11 子項為 `app_data_file`；`--apply` 須同時帶 `--confirm-relabel-market-de`，僅對單一 DE 目錄 `chcon -R`，零 `pm clear` / 零全域重標）及 `tools/test_fix_market_de_selinux.py`（5/5 PASS）。
- **`ea593c4`（TASK-D，精準 AudioX）**：確認 `AudioEffectCenter.apk` `Lf0/b;.d()/.e()` 後，在 `tools/build_rom.sh` 保留通用 `oplus.software.audio.audioeffect_support`，僅停用 `audiox_support` 與 `effect.combined`（保留 `dualspk_support`），並於 `tools/verify_rom_offline.py` 加入反向斷言。
- **TASK-E（自動亮度／AOD）**：Fix 6 實機確認喚醒後 `AutomaticBrightnessStrategy` 已執行 `3751.316 -> 4449.3438`，`tcs3701` 事件正常（`realTimeLux=21.0 finalLux=24.0`）；保留 Fix 6 RRO 亮度曲線與 Doze `0.062992126`，待亮屏暗→亮→暗三輪實測。
- **TASK-G（SoundTrigger → 留待 Fix 9）**：公開參考樹為 Audio HAL 6.0，實機為 **32-bit Audio HAL 7.0**（`/vendor/lib/hw/android.hardware.audio@7.0-impl.so`），缺 `sound_trigger.primary.lahaina.so`、`android.hardware.soundtrigger@2.3-impl.so` 及對應 VINTF／合法模型；維持 `⚠️ 安全降級`，不冒險混換 vendor HAL。
- **TASK-H（VoLTE / IMS → 留待 Fix 9）**：保留 `⏸️ 受外部條件阻塞`（槽 0 同時見 `mImsRegistered=true` 與 `MmTel Voice=false`；donor `ImsRadioHalFactory` 無 HIDL 分支），待取得合法同簽名 ColorOS 15/16 HIDL `ims.apk`。

## Fix 8 未結案項目研究

詳見 [診斷證據、公開原始碼與驗收計畫](diag/fix8_research.md)。下列判斷優先於舊版狀態描述。

- 槽 0 的 `mImsRegistered=true` 與 MMTEL `Voice=false` 同時存在。實機 donor `ImsRadioHalFactory` 僅選 AIDL 或 NotSupported，vendor 是 HIDL 1.7。先查實際通話承載及同簽名候選，未證實有可替換 APK。
- `tools/install_delapps_dirty.py:31,35` 提示名錯誤。Fix 7 主 Manifest 是 `com.oplus.melody`、`andes.oplus.documentsreader`，模擬七包全裝仍誤判兩項。先核對 Fix 8 主 Manifest 再修工具，未經確認不要安裝。
- `getUIsohValue()` 在 ensureConnect 失敗時仍回 -1，Health HAL 直接 SOH 為 0，3048000/5000000 只可作容量比。SoundTrigger 已有 32 位配套及 XML，仍缺相容 STHAL、實作與註冊。商店標籤異常集中在 DE 目錄，勿清資料。

> **【極重要：實機硬件特殊情況】** 用戶已**物理拆除 NFC 及閃光燈／手電筒（Flashlight / Torch）硬件**。相關缺失與直接報錯一律標記為 `⏭️ 硬件已拆除，排除`，**嚴禁**嘗試修復已拆除硬件、放寬 SELinux 或移除共用相機／支付框架。

## Fix 8 整合進度（基於 Fix 7 `7bb6bfc`）

- **`4ef73db`（TASK-1，Contacts `StackOverflowError`）**：新增 `init/vili_boot_defaults.sh` 並在 `init/zz_vili_port.rc` 的 `sys.boot_completed=1` 單次呼叫（僅當 `Settings.System.DarkMode_BackgroundMaxL_System` 為 `null`/空時補設預設值 `8.0`，永不覆蓋用戶設定），針對 `NightModeUtils.kt` 遞迴，待實測。
- **`28de4ca`（TASK-2 / TASK-9，AudioX & DmtpClient）**：於 `tools/build_rom.sh` `disable_sub` 停用 `oplus.software.audio.audiox_support`、`audioeffect_support`、`effect.combined` 及 `oplus.software.radio.virtualmodem_support`（保留 `dualspk_support`），目標消除舊版 2,619× `createEffect() error -2` 與 15,989× `radio` → `DmtpClient` AVC 輪詢（零違反 `radio` 紅線）。
- **`a11a255`（TASK-5，Oplus ICharger 查詢風暴）**：`tools/patch_oplus_services.py` 新增第 5 號補丁短路 `OplusBatteryServiceFeature.ensureConnect()Z` → `return false`（目標消除舊版 20,760× `getIChargerService fail`），保留小米標準 `power_supply` 安全充電與溫控。
- **`3136e25`（TASK-8，髒刷 `del-app` 補裝工具）**：新增 `tools/install_delapps_dirty.py`（已於 Fix 8 Final `aaabf0a` 修正兩個套件名並加入純 Python AXML 解析與離線單元測試）。
- **`3da090d`（TASK-10，工具與腳本防呆加固）**：一次修復 `BUILD-01`、`XML-01`、`META-01/02`（`build_rom.sh`）、`OTA-03`（`oplus-ota`、`download_donor.py`）、`ELF-01/02`（`patch_vili_vendor_hals.py`）、`ELF-03`/`AUDIT-01`（`patch_qspm_waits.py`）、`INIT-01/02`/`RRO-01`/`AUDIT-03`/`META-01`/`POL-01`（`verify_rom_offline.py`）、`FLASH-02/03`（`flash_helper.ps1`）。
- **Fix 8 Final CI 成品與校驗（`dev-test-v1`，推薦刷入目標）**：
  - [CI Run 53286567107](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53286567107) **SUCCESS**（24m25s），`BUILD_REVISION.txt` = `source_rev=96b070655d933d7ffcdb2b8a46777ed9508f6e75`。
  - 本機路徑：`C:\Users\Andy\.gemini\antigravity\brain\6e12d7ff-e8e8-4016-bd7c-cac779735c53\scratch\vili-fix8-final\super.img`（`vili-fix6` / `vili-fix7` / `vili-fix8` 回退備份均完好保留）。
  - 大小：`7,908,359,228 B`（`7.365 GiB`）；SHA-256：`e2ee116888fdb39e49a4120152cd2159282b48ff95cf98a75a9c1a894a7c4819`（4 分卷與完整映像皆校驗相符）。
  - Sparse header：`magic=0xed26ff3a` v1.0、`blk_sz=4096`、`total_blks=2,228,224`、`total_chunks=238`、展開 `9,126,805,504 B`；**TOTAL 7,542.2 / 8,683.2 MiB（餘量 1,141.0 MiB）**。
  - 全套 7 個 `oplus-services.jar` 補丁、`Verify 1/6–6/6`（含 `audioeffect_support` 保留、`audiox_support`/`effect.combined` 停用、`vili_boot_defaults.sh`、`POL-01`）、`secilc -c 31/32/33`、`fsck.erofs` 全數 PASS。
- **Fix 8 歷史回退版本（`dev-test-v1` 前一版，保留不覆蓋）**：
  - 首輪 [Run 53279534354](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53279534354) 建置驗證通過，dev-test 發布遇 GitHub Releases API 臨時 HTTP 500。
  - 補上重試退避保護 `0f396f8` 後，**[Run 53282028617](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53282028617) SUCCESS**（24m55s），`BUILD_REVISION.txt` = `source_rev=0f396f8464f3c2d471cebee0cee7ddbc699617d3`。
  - 本機路徑：`C:\Users\Andy\.gemini\antigravity\brain\6e12d7ff-e8e8-4016-bd7c-cac779735c53\scratch\vili-fix8\super.img`（`vili-fix6`、`vili-fix7` 備份均完好保留）。
  - 大小：`7,908,359,228 B`（`7.365 GiB`）；SHA-256：`88be9aa8920baff9f0e9c1a1e322c7cc6b45aa79bf1f1ca5ef485300e85acab5`（4 分卷與完整映像校驗相符）。
  - Sparse header：`magic=0xed26ff3a` v1.0、`blk_sz=4096`、`total_blks=2,228,224`、`total_chunks=238`、展開 `9,126,805,504 B`。
  - 分區容量：`system.img` 5,607.4 MiB / `system_ext.img` 837.0 MiB / `product.img` 143.9 MiB / `vendor.img` 952.9 MiB / `vendor_dlkm.img` 0.3 MiB / `odm.img` 0.8 MiB；**TOTAL 7,542.2 / 8,683.2 MiB（餘量 1,141.0 MiB）**。

## Fix 7 映像與刷前基線（保留不覆蓋）

- [CI 53271457422](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53271457422) 成功，來源與本機 `BUILD_REVISION.txt` 同為 `7bb6bfcc8bdd211296b5e46ecb13d7dc0fe4731a`。本機 `C:\Users\Andy\.gemini\antigravity\brain\6e12d7ff-e8e8-4016-bd7c-cac779735c53\scratch\vili-fix7\super.img` 共 7,908,359,228 B，重算 SHA-256 `528a000ba8ddb9f95ed95f7a5a26339ab8006437054b918dda3c418ea0ddaf56` 相符。Sparse 238 chunks，展開 9,126,805,504 B，邏輯總量 7,908,589,568 B，距上限 1,141.0 MiB。
- CI 僅檢查 App 目錄，另直接核對 Fix 7 的 `system_a` EROFS，以下 10 個 APK 均為非空檔案（Melody.apk 28,603,315 B）。Fix 6 手機對應路徑仍為 0/10，抽樣見缺失 RomUpdate、UserCenter、CardService、Melody provider。刷後須驗證安裝、provider、Enco X3 彈窗與控制。
- **Fix 6 本次開機**：Root 正常、Enforcing。17:15 左右 `.qtidataservices` PID 3566 與 `traced` 均已連續運行約 2h45m，UID 10119 在受限網路清單，未見 restarting，指紋 HAL deaths 0。Codec2=4、Doze=0.062992126 只確認配置。14:35:28 通訊錄 `preInflate` 有一次 `StackOverflowError`，堆疊見 `NightModeUtils.kt`（已於 Fix 8 `4ef73db` 修正）。
- **基線狀態更新**：AudioFlinger `createEffect() error -2`（已於 Fix 8 `28de4ca` 停用 AudioX）、`getIChargerService fail`（已於 Fix 8 `a11a255` 短路）、`DmtpClient` `radio` AVC（已於 Fix 8 `28de4ca` 停用 `virtualmodem_support`）、SoundTrigger `Modules have not yet been enumerated.`（`⚠️ 安全降級`，vendor 無 `sound_trigger*.so`）、VoLTE/IMS `service IMS is not available. [PHONE0]`（`⏸️ 受外部條件阻塞`）、NFC／閃光燈（`⏭️ 硬件已拆除，排除`）。

## 本輪建置與交接

- **Fix 6 (`82e3fd5`) 實機驗證 PASS**：
  - `debug.stagefright.ccodec=4`，全套 13 個高通硬體 Codec2（`c2.qti.hevc`/`vp9`/`avc`/`mpeg2`/`heic`）恢復上線且 `rank: 256`（優先於軟解 `512`）。
  - AOD 亮度：`mDefaultDozeBrightness=0.062992126`、`mScreenBrightnessDozeConfig=0.062992126`；巢狀 `config_sfps_sensor_props=@218169352` 完整保留、`FingerprintProvider/defaultHIDL` `HAL deaths: 0`。
  - Perfetto `init.svc.traced=running`、`perfetto --query` 回報 `Perfetto v54.0`（0 vsock 報錯、0 重啟）。
  - CNE `.qtidataservices` PID 3566 開機 6 分鐘 0 崩潰（`Connected to service SUCC`）、0 條 `init -> shell` SELinux 拒絕。
  - SukiSU 預載檔 `/my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk` 與 `oplus.software.modify_apk_file_name` 均已就位；Root `uid=0(root)`、SELinux `Enforcing`、5G `primaryLevel=4`、有線 USB ADB 正常。
  - 另觀察到背景 `com.android.contacts` 出現一次 `NightModeUtils` `StackOverflowError`，待後續留意。
- **Fix 7（方案 A）恢復誤刪的 10 個 ColorOS 生態／工具 App**：
  - 由 `tools/build_rom.sh` 恢復保留：`KeKeUserCenter`、`CardService`、`RomUpdate`（3 個核心生態服務），以及 `del-app` 下的 `Melody`（`SYS-01` Enco 耳機彈窗／控制）、`Health`、`BackupAndRestore`、`OcrScanner`、`OplusDocumentsReader`、`OppoTranslation`、`Shortcuts`。
  - 繼續移除：`OplusCamera`（改用 `Aperture`）、`OTA`/`Cota`/`SAUHelper`、`DCS`、Facebook、商業廣告與推廣 `del-app`、`my_product/del-app`。
  - `tools/verify_rom_offline.py` 已補齊 `KeKeMarket` 與上述 10 個恢復目錄的離線存在性檢查。
  - 一併納入先前提交：`4178ef6`（OTA `ZERO=6` 與分區雜湊校驗）、`2b3a9b9`（targets 規範化＋Windows `mke2fs` 雜湊固定）、`5b67ea4`（2 條 Qualcomm Perf `dontaudit`）。
  - **髒刷備註**：先確認核心服務與 del-app 的實際安裝狀態，缺 Melody 時須經授權再補裝。手機端路徑要用裝置端安裝工具，或先拉回電腦再用 adb install。
- **歷史建置紀錄**：`5b67ea4` Run [53257206420](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53257206420) 成功（本機 `ROM_成品_一鍵刷機包/Fix6-5b67ea4/super.img`，`super` 剩餘空間 1,520.3 MiB）；`82e3fd5` Run [53256073487](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53256073487) 成功。
- **指紋與 CNE 技術備註**：指紋採用巢狀資源（`0x0d010008`），框架 AIDL 路徑用 `getResourceId` 讀外層，禁止攤平。CNE 實機 `--check` 顯示 UID 10119 已列入，普通 vendor app 授權由 UID 後備完成。

> Fix 5 實機評估見 `CHECKLIST.md`。以下實機資料取自原驗收，Fix 6 建置與校驗結果見上方。

## 1. 當前實機狀態（Fix 5 `e4d2d9f` 已刷入並驗證）

- **刷機紀錄**：已安全髒刷 `dev-test-v1` `super.img`（SHA-256 `7b2949884786a918e596490e34d994f522847b2a3b9de56885cf48fa1800d2b2`，未清資料、未動任何高危分區），SELinux `Enforcing`，Root `uid=0(root)` 正常。
- **Fix 5 驗證 PASS**：
  - **5G 實心訊號格**：`patch_oplus_telephony --check` 4/4 PASS、零 `VerifyError`、`MobileIconInteractor` 回報 `primaryLevel:4 / shownLevel:4`（`NR_NSA`），用戶截圖確認狀態列右上角已顯示 5G 實心滿格。
  - **實機手測 PASS**：NFC 拍卡讀寫、戶外 GPS 搜星、雙揚聲器播放與麥克風錄音、側邊指紋（`FingerprintProvider/defaultHIDL`, `HAL deaths: 0`）、OPPO 商店直裝（`KeKeMarket`）、1080×2400 @ 120Hz / 73px R 角 / 102px 挖孔、有線 USB ADB 全部正常。
- **實機手測＋體檢發現的新問題（均已定位並納入 Fix 6 或追蹤表）**：
  - **4K 錄影＋4K/HDR 硬解失效**（`BUG-14`）：donor `/system/build.prop:207` `debug.stagefright.ccodec=1` 隱藏 11 個高通 Codec2 硬體編解碼器並將 AVC 壓至最低優先級 `rank: 4294967295` → **已於 Fix 6 改為 `=4`**。
  - **息屏／AOD 異常**（`BUG-15`）：`mDefaultDozeBrightness=0.0`，進 `DOZE` 背光跌至 `1.0`（低於面板下限 `222/8191`）→ **已於 Fix 6 補上 `config_screenBrightnessDoze=17` + `config_screenBrightnessDozeFloat=0.062992126`**（`0.06299 × 8191 ≈ 516`）。
  - **背景 `.qtidataservices` CNE 每 ~2min 崩潰**（`BUG-11/13`）：`CneApp` 缺受限網路權限 → 已於實機套用 `uids_allowed_on_restricted_networks=10119`（備份於本機 `ROM_成品_一鍵刷機包/BUG11-c543703f-before.json`，可用 `python -B tools/fix_cne_network.py --serial c543703f --check/--rollback` 核查或回退），並於 **Fix 6 整合開機腳本與白名單**。
  - **Perfetto `traced` 每 5s 重啟**（`BUG-02`）：`vsock://-1:2010` 對上內核 `CONFIG_VSOCKETS=n` → **已於 Fix 6 移除**。
  - **SukiSU Nova 全新安裝自動預載**：反組譯 `OplusRemovableAppManager.copyPackageToData()` 確認啟用 `oplus.software.modify_apk_file_name` 並將 APK 命名為 `my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk`，首次開機可自動複製至 `/data/app/com.sukisu.nova-preload/base.apk` 供 `throne_tracker.c` 掃描（對保留資料髒刷零影響）→ **已於 Fix 6 整合**。

## 2. Fix 6 整合變更清單（對應本輪推上 `main` 嘅 commits）

1. **`b1fc7c4`（Perfetto `traced`）**：`tools/build_rom.sh` 移除 `product/etc/build.prop` 的 `traced.relay_producer_port=`，`tools/verify_rom_offline.py` 補離線門檻。
2. **`4acd383`（`FLASH-01` 刷機腳本防呆）**：`flash_template/Flash_Linux_macOS.sh` 強制明確指定 `keep` 或 `clean` 並要求二次確認 `ERASE` / `--confirm-wipe`。
3. **`84fa21f`（4K Codec2 + CNE 權限修復）**：
   - `tools/patch_vili_system.py`：原地修改 `system/build.prop`（`debug.stagefright.ccodec=4`）與 `privapp-permissions-qti.xml`（`com.qualcomm.qti.cne` 白名單）。
   - `init/vili_cne_network.sh`、`init/zz_vili_port.rc`、`tools/fix_cne_network.py`、`tools/build_rom.sh`、`tools/verify_rom_offline.py`：開機 `exec_background u:r:shell:s0` 單次檢查並補齊受限網路 UID（已核對 ColorOS 17 `plat_sepolicy.cil` 具 `(allow init shell (process (transition)))` 與 `shell_exec` 規則）。
4. **Fix 6 收尾修正（本 commit）**：
   - `overlays/ViliFrameworkOverlay/res/values/config.xml`：新增 `config_screenBrightnessDoze=17` 與 `config_screenBrightnessDozeFloat=0.062992126` 修復 AOD；**保留巢狀 `config_sfps_sensor_props` → `@array/config_sfps_sensor_props_0`**（反組譯 `services.jar` `FingerprintProvider.getWorkaroundSensorProps()` 確認必須以 `getResourceId(i, 0)` 讀巢狀陣列，禁止攤平）。
   - `tools/build_rom.sh`：加入 `oplus.software.modify_apk_file_name` 並將預載檔改為 `my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk`。
   - `tools/verify_rom_offline.py`：同步校驗巢狀 `config_sfps_sensor_props`、AOD Doze 亮度與 SukiSU 預載路徑／開關。
   - 納入 `CHECKLIST.md` 與更新後 `diag/bug_report.md`、`HANDOFF.md`。

## 3. 剩餘已知問題與獨立追蹤項（詳見 `CHECKLIST.md` / `diag/bug_report.md` / `TASKS.md`）

| 優先級 | 項目 | 狀態與策略 |
|---|---|---|
| P1（外部條件阻塞） | **VoLTE / IMS**（`org.codeaurora.ims`） | `⏸️ 受外部條件阻塞`：`android.uid.qtiphone` 三套件共用 OnePlus `platform` 簽名（`E4980240...BF9E`），禁止混換 Infinity-X APK 或繞過簽名；須合法取得同簽名 ColorOS 15/16 HIDL `ims.apk` 並通過 `dex2oat64 --compiler-filter=verify`。 |
| 待複測 | **自動亮度（BUG-07）** | **更正：不再判定為硬件故障**。Fix 6 實機 `tcs3701`（`0x33`/`0x34`）已枚舉並回報 42 筆事件（66/56/48/21 lux）；`OplusBrightnessAmbientAdapter` 取樣時螢幕 OFF，刷 Fix 8 後須亮屏測遮光／強光切換與跨開機穩定性。 |
| P2 | **SoundTrigger 語音喚醒**（`BUG-05a`） | `⚠️ 安全降級`：vendor 無 `sound_trigger*.so` 且 VINTF 無 `ISoundTriggerHw`，僅啟動時記錄一次即止，不影響錄音、通話與語音輸入。 |
| 排除 | **NFC / 閃光燈／手電筒** | `⏭️ 硬件已拆除，排除`：用戶已物理拆除 NFC 與閃光燈硬件，相關報錯排除，不改 SELinux 或框架。 |
| P2 | **電池健康 SOH 顯示**（`BUG-04`） | `OplusBatteryServiceFeature.ensureConnect` 已於 Fix 8 `a11a255` 短路停止 20k+ 查詢；實際標準 sysfs `charge_full=3048000 / design=5000000`（估算 ~61–67%，`cycle_count=582`），不硬編碼或偽造原廠認證。 |
| 追蹤中 | **殘餘 `priv_app_36` AVC 與待手測項** | `priv_app_36 -> app_data_file`（4,277×）為髒刷遺留 `com.heytap.market` 標籤，未經用戶同意不清除 `/data`。 |
| 待實機手測 | 語音通話/CSFB、Enco X3 藍牙耳機彈窗、低電量快充瓦數、拔線過夜深睡 | 待 Fix 8 髒刷後實測回報。 |

## 4. 下一步行動

1. **等待用戶明確授權**後再重啟進入 Fastboot 髒刷 `scratch\vili-fix8-final\super.img`（保留資料、不加 `-w`、不動高危分區、`boot`/`vendor_boot`/`vbmeta` 或基帶）。
2. 刷後用 `python tools/install_delapps_dirty.py --serial c543703f --check`、`python tools/check_battery_health.py --serial c543703f`、`python tools/fix_market_de_selinux.py --serial c543703f --check` 做只讀基線，經授權後才補裝缺項或重標商店 DE；驗收通訊錄深色模式、AudioFlinger、OplusBatteryService、`TheiaUtil` NPE、`DmtpClient` AVC、亮屏自動亮度、Enco X3 彈窗及全部既有功能回歸。
3. 實機關鍵項目通過後，刷新 `built-baseline-v1` 再評估正式發布 `v1.0.0`。
