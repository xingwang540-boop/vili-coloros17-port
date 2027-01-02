# HANDOFF.md — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

> **最新狀態（2027-01-03 00:35 HKT）**：實機 `c543703f` 運行 **Fix 8 Final v2（`5c2fd09`）** + 臨時驗證模組 `vili_leica_cam_test` v4（已實測通過 108MP 真超清與人像 UI）。**Fix 9 全部可安全收口項目已整合完畢**（Leica 相機 v6.7 v4 `1c0a82d` + Codex 9 項 `del-app` / `OPPOStore` / `O Relax` `ad38084` + HeyTap 軟件商店原生逐 App `OplusModelUtil` 機型白名單 `9fe847a` + 停用 ColorOS `horae` / `sys_thermal_config` 雲控溫控並保留小米硬體溫控 `33f34c3` + 消除 `AEC.AudioxService` 3 秒重建循環 `a789c55`），準備執行單次 Option B 增量 CI（`targets=system,system_ext,product,vendor`）。

## 2027-01-03 00:35 HKT Fix 9 最終收口（已整合進 `main`，待 CI 打包與上機驗收）

- **`1c0a82d`（HyperOS 3 Leica 相機 v6.7 v4，實機已通過測試）**：修復 `classes.dex` `LF1/w3;->a()` 108MP binning 迴圈過早跳出（實拍驗證 `9000×12000` 真 108MP + `Xiaomi 11T Pro` 徠卡浮水印）與 `classes12.dex` `Munch->G6()Z=false` 移除人像模式底部異常黑方塊；全景模式屬 Morpho `libmorpho_sensor_fusion.so` 原廠品牌授權限制（不破解）。刷入 Fix 9 `super.img` 前須卸載/停用臨時 KSU 模組 `vili_leica_cam_test`。
- **`ad38084`（Codex 補裝與生態清點）**：保留 `OPPOStore`、排除 `Gamecenter`、以固定 SHA-256 併入 `ORelax` 2.2.35，並同步驗證 `OplusGames`（遊戲空間）與 9 個 `del-app` Manifest（8/8 單元測試 PASS）。
- **`9fe847a`（HeyTap 軟件商店 P1 機型過濾修復）**：反組譯 `KeKeMarket.apk`（9 DEX + 25 `.so`）確認 `libocstool.so` 零讀取 `ro.product.*`，`detail/v4/downloader` 所有 Header（`otaver`/`romName`/`oplusverbs`/`Brand`/`Region`/`OplusBuild`）皆已符合 `PJZ110` CN，唯一差異為 `User-Agent`/`sysUA`/`Ext-System` 讀 `Build.MODEL=2107113SG`；同時確認 `MiuiCamera` 有 44 處讀取 `Build.MODEL/DEVICE/PRODUCT`，故**嚴禁改全局型號**。改採 ColorOS 17 原生 `oplus-framework.jar` `OplusActivityThreadExtImpl -> OplusModelUtil.setCommonLittleTailCptWhiteList()`：`my_manifest/build.prop` 新增 `ro.product.oplus_model=PJZ110`（保留 `ro.product.model=2107113SG`），並於 `system_ext/oplus/oplus_cpt_list.xml` 對應 CPT ID `740`（`char2int("bcm")==740`）新增 `<bcm>com.heytap.market</bcm>`；零重簽 APK、零影響其他 App。
- **`33f34c3`（停用 ColorOS 軟件／雲控溫控 `horae` + `sys_thermal_config`）**：`system_ext/etc/build.prop` 與 `init/zz_vili_port.rc`（涵蓋髒刷已持久化屬性）設 `persist.sys.horae.enable=0`，徹底停止每 5 秒報 `/proc/shell-temp` 失敗並偽造 `39.0°C` 之 `horae` 守護進程；`my_stock/etc/ThermalServiceConfig/sys_thermal_config.xml` 設 `isOpen=0` / `is_feature_on=0`；**100% 保留**小米 `mi_thermald`、`vendor.thermal-hal` 及 `RomUpdate.apk` 本體。實測 `Battery.apk` `Llb/h;` 本地 `/etc/temperature_profile` 不存在且 `sys.thermal.enable=false`。
- **`a789c55`（TASK-D `AEC.AudioxService` 3 秒重建循環）**：反組譯 `AudioEffectCenter.apk` `BootCompletedReceiver` 與 `Lf0/b;` 確認直讀 `ro.oplus.audio.effect.type=audiox_merge`（`/my_product/build.prop` 重複出現 2 次）；移除該屬性後開機不再啟動 `AudioxService`，完整保留 `audioeffect_support`、`dualspk_support`、麥克風、藍牙音訊與 Codec2。
- **兩項深度核查更正（不硬改、誠實記錄）**：
  1. **自動亮度（`BUG-07`）**：反組譯 `oplus-services.jar` 證實 `mLuxTable size=0` 僅屬未啟用之 `VisualComfortCurveConfig`，主自動亮度 `BrightnessModel.splineCurve`（45 點 `0..180000 lux`）已正確載入；本次重開機後失效係因熱重啟間歇性未枚舉 `tcs3701`（`mLightSensor=null`、`mainLightSensorName=ARC`）加上手動拉滿亮度形成平坦 `dragCurve`（`487–493 nit`）。待 Fix 9 冷開機後檢查 `tcs3701` 枚舉與重置自動亮度開關。
  2. **Contacts `preInflate` `StackOverflowError`（TASK-1）**：反組譯 `Contacts.apk` `b15.<init>` / `hq6.e` 證實 `table=0` 確為 `Settings.System`（已由 `vili_boot_defaults.sh` 補齊 `8.0`），但背景 `preInflate` 在 `Application` 綁定前呼叫 `ctx.getApplicationContext()` 回傳 `null`，令 `hq6.e()` 提前回傳 `-1.0f` 觸發遞迴；因 `Contacts.apk` 屬 Oplus 簽名系統套件（`57325aba`）且前台打開正常，不重簽 APK。

## 2027-01-02 23:03 HKT 遊戲空間、補裝及軟件商店排查

- 實機 user 0 已補裝原 donor OPPO 商城 `com.oppo.store` 5.3.0、O Relax `com.coloros.relax` 2.2.35。後者不在 donor，來自 safeapkdownload.com，和 APKMirror 發佈的檔案 SHA-256、簽名指紋一致，apksigner v2/v3 通過。APK 留於 `scratch/vili-fix9-apps/apks`。OPBreathMode 是禪定空間。用戶要遊戲空間，已卸載的遊戲中心 `com.nearme.gamecenter` 不要重裝。
- 已啟用手機管家 `com.coloros.phonemanager/com.oplus.phonemanager.FakeActivity` 和原有遊戲助手 10.40.22 `com.oplus.games/com.oplus.assistant.activity.StartActivity`，實測能進 ClearMainActivity 和 JumpSpaceActivity。遊戲助手啟動後自行切到 SpeedUpStartActivity 別名。僅改實機桌面入口，小布語音未複測。需要還原時對相應別名使用 `pm default-state --user 0`。
- HeyTap 軟件商店 `com.heytap.market` 26.8.60_CN 搜「手机管家」無對應 App。22:56–22:57 逐一用套件 ID 開詳情，手機管家、管家 Lite、計算機、天氣、健康、OPPO 商城、瀏覽器、O Relax、遊戲中心均顯示尚未上架。ONET 主接口 `detail/v4/downloader` 9 次 HTTP 200、contentLength 206，同期微信 4164、京東 5491 且正常顯示安裝／打開。部分 bottom 請求為 -1，亦有 bottom 200 仍未上架。未見可判定原因的業務碼。實機 CN 標記、OnePlus 品牌配 2107113SG 型號（tools/build_rom.sh 628–636），未證實機型篩選。下一步以同版原廠 ColorOS、相同區域及網絡對照相同套件，先勿改機型或清資料。
- `com.oplus.apprecover/.view.AppRecoverActivity` 實測「無應用」。`/data/oplus/os/removableapp/removable_app_state.xml` 有 15 筆，全為 uninstalled=false，未列遊戲中心、O Relax、OPPO 商城。此清單不能代表商店目錄。
- 本地 HEAD `9181e72` 上未提交。tools/build_rom.sh 保留 OPPOStore、排除 Gamecenter、加入 O Relax。新增 tools/prepare_orelax.py 優先核對 `$BASE_IMG/ORelax.apk`，缺檔時依賴第三方鏡像，長度及 SHA-256 不符即停。tools/install_delapps_dirty.py、tools/verify_rom_offline.py 與 tools/test_install_delapps_dirty.py 同步 9 項，另核對 OplusGames。8 個測試、9 個實際 manifest、遊戲助手包名、錯檔拒絕、py_compile、sh -n、LF 通過。未跑完整 CI 或驗證新映像容量。未重啟、刷機或改商店資料。

## 2027-01-02 22:29 HKT 截圖應用核對

- 只讀 ADB 檢查主用戶 0。針對清單和相關服務逐包核實 48 個套件為已安裝、未隱藏、未暫停及啟用狀態，含此前補裝的 7/7。電話、短訊、桌面預設為 Contacts、Mms、OplusLauncher。HeyTap 瀏覽器已裝，預設為 Chrome。
- 未找到獨立 O Relax、OPPO 商城、遊戲中心或完整 FinShellWallet。已裝軟件商店、遊戲空間、TasWallet（有錢包設定與卡片處理入口）。不要把組件存在等同完整支付或卡片可用，NFC 已拆除。小米 MiuiCamera 與 Aperture 都已註冊，未找到 OPPO 原廠相機。僅憑當前安裝路徑不能認定已刷 Fix 9。
- 相簿 APK 含 AI 編輯、修復及消除插件，便簽與錄音有摘要入口。小布助手、記憶、跨屏互聯、雲服務、帳號和健康均已裝。未測雲端 AI、同步、登入及功能可用性。本次沒有安裝或變更手機。

## Fix 9 整合進度（待用戶決定是否併入剩餘項目一次 CI）

- **HyperOS 3 Leica Camera v6.7（`MiuiCamera 6.7.0002800`，本 commit）**：
  - 來源固定：`skyyverse/proprietary_vendor_xiaomi_miuicamera@c405c6d93d526ce2a06a096fdfcc57171fd028fe`（APK `217,571,213 B`，SHA-256 `0aee0178...11b7`，`dex\n039\x00`，`sharedUserId=False`，Android 17 原生免改 `framework.jar`，26 內建 Leica LUT + 20 vendor LUT PNG、`OLivePhoto XMP` 動態相片）。
  - 新增 `camera/shims/libgui_shim_miuicamera.c`（零依賴輸出 `_ZN7android18BnProducerListener16onBufferDetachedEi`）、`camera/configs/{public.libraries-xiaomi.txt,privapp-permissions-miuicamera.xml,default-permissions-miuicamera.xml,miuicamera-hiddenapi-package-whitelist.xml,vili_vendor_camera_sphal_libs.txt}`。
  - 新增 `tools/fetch_patch_miuicamera.py`（固定 SHA-256 原子下載、ELF64 驗證、純 Python `classes2.dex` `LDw/a;->m` 去 `munch` 閘門 + Dalvik 邊界校驗、固定 `baksmali/smali-2.5.2.jar` 修補 `classes12.dex` 為 `3:12000x9000` 與 `Xiaomi 11T Pro`、保留 `compress_type` 重打包、`zipalign`、固定 AOSP `testkey` 簽名）與 `tools/test_fetch_patch_miuicamera.py`（6/6 PASS）。
  - 接通 `tools/patch_vili_system.py`（`com.android.camera` 加入 privapp/aux 白名單與 `ro.product.mod_device=vili_global`）、`init/zz_vili_port.rc`、`sepolicy/vili_sepolicy.cil`（最小化 `priv_app`/`priv_app_36`/`priv_app_37`/`platform_app`/`platform_app_36` 規則，零 `app_data_file:file execute`、零 `radio` 授權）、`tools/build_rom.sh`（同時保留 `Aperture` 作安全備份；`vendor` 裝入 20 個 LUT PNG、補 `vendor.camera.aux.packagelist`、將既有 `vendor/lib64` 小米相機 sphal `.so` 標為 `same_process_hal_file`）、`tools/verify_rom_offline.py` 與 `.github/workflows/build-rom.yml`（新增 `gcc-aarch64-linux-gnu`）。
  - **重要**：本版動到 `vendor/`，下次 CI 必須執行 `targets=system,system_ext,product,vendor`。
- **已查明根因、待用戶確認是否併入同一輪 Fix 9 CI**：
  1. **ColorOS 溫控雲控（`Battery.apk` `Llb/h;.R0()` / `horae`）**：實機 `sys.thermal.enable=false`、`rom_update.db` 空，目前未生效；可精準停用 `horae`（免 `/proc/shell-temp` 每 5s 報錯）與封死 ColorOS 低健康度雲控，**絕對保留**小米 `mi_thermald`、`vendor.thermal-hal` 及 `RomUpdate` 本體。
  2. **亮屏自動亮度凍結（`BUG-07`）**：`tcs3701` (`0x33`/`0x34`) 實機已送出 4,588 筆真實 lux 事件；根因在 `dumpsys display` 顯示 `mLuxTable size=0`、`mNitTableLevel1..6 size=0`（ColorOS 17 `OplusAutomaticBrightnessController` 未匹配 `vili` 面板 ID 導致亮度曲線全空）。
  3. **Contacts `preInflate` `StackOverflowError`（TASK-1）**：`DarkMode_BackgroundMaxL_System=8.0` 已生效，但仍出現遞迴，須追 `lq6.c()` 其餘分支。
  4. **`AEC.AudioxService` 每 3 秒重建 `AudioxEffect`（TASK-D）**：`BootCompletedReceiver` 直接讀取 `ro.oplus.audio.effect.type=audiox_merge`。

## Fix 8 Final v2 刷後授權操作與複檢（2027-01-02 20:57–21:15 HKT）

`ae709af` 之後實機仍為 v2。已完成兩項用戶授權操作並核清三項回報：

- **TASK-C 商店 DE SELinux 已修復（PASS）**：執行 `fix_market_de_selinux.py --serial c543703f --apply --confirm-relabel-market-de`，`/data/user_de/0/com.heytap.market` 與全部 11 個子項皆重標為 `u:object_r:privapp_data_file:s0:c512,c768`（`0/12` 不符、新 `dmesg` `priv_app_36.*app_data_file` AVC 歸 `0`、零資料遺失）。
- **TASK-A 7/7 `del-app` 已補裝（PASS）**：因 ColorOS 攔截 shell `adb install` 彈出確認框，改以授權 root `pm install -r --user 0 /my_stock/del-app/...` 全部裝好；`install_delapps_dirty.py --check` 確認 `7/7 present, 7/7 installed in user 0`，`Melody` 三個 Provider 皆已註冊，**OPPO Enco X3 原生 Melody 介面已可正常使用**（盒 80%、L/R 100%、降噪／關閉／通透、雙連、Hi-Res、空間音頻、大師調音、黃金聽感）。
- **Enco X3 裝置圖未載入**：非 ROM Bug；`Melody_WhitelistRepository` 連 `iot-earbuds-cn.heytapmobi.com` 解析到 `127.0.0.1` / `0.0.0.0:443`（區域網路 DNS `192.168.0.7` 過濾），切流動數據或放行域名即可載入。
- **BUG-07 亮屏自動亮度未通過**：已定位根因為 `mLuxTable size=0`（見上方 Fix 9 待併入項）。
- **BUG-14 4K 播放複檢**：`c2.qti.vp9.decoder` 已註冊 `rank: 256`、`3840x2160@60`、HDR `[2,3,4]`，YouTube 截圖上限 `1080p60` 實走 `c2.qti.avc.decoder`（疑 Fix 5 舊快取），待清 YouTube 快取／實測 Aperture 後置 4K 錄影確認。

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

1. 目前已刷 Fix 8 Final v2，勿再刷首版 Fix 8 Final（有 VerifyError）。先按文首三項複檢處理，另跟進 Contacts 與 AudioX。
2. 刷後用 `python tools/install_delapps_dirty.py --serial c543703f --check`、`python tools/check_battery_health.py --serial c543703f`、`python tools/fix_market_de_selinux.py --serial c543703f --check` 做只讀基線，經授權後才補裝缺項或重標商店 DE；驗收通訊錄深色模式、AudioFlinger、OplusBatteryService、`TheiaUtil` NPE、`DmtpClient` AVC、亮屏自動亮度、Enco X3 彈窗及全部既有功能回歸。
3. 實機關鍵項目通過後，刷新 `built-baseline-v1` 再評估正式發布 `v1.0.0`。
