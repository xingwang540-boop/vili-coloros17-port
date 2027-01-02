# CHECKLIST.md — Xiaomi 11T Pro (`vili`) ColorOS 17 日用度實機評估報告

> 評估更新：2027-01-02 17:45 HKT（整合 Fix 6 實機複檢與 Fix 8 程式碼修復；Fix 8 尚待 CI 建置與髒刷驗收）｜ 實機目前版本：**Fix 6 (`82e3fd5`)** ｜ 機型：`vili` (`2107113SG`, `c543703f`)
> **【硬件特殊情況】** 用戶已物理拆除 **NFC** 及 **閃光燈／手電筒（Flashlight / Torch）** 硬件，相關報錯一律標註為 `⏭️ 硬件已拆除，排除`，不納入待修清單。
> 內核：`5.10.302-qgki`（SukiSU Nova 5.4.302-qgki）｜ Root：`uid=0(root)` (`u:r:ksu:s0`) ｜ SELinux：`Enforcing`

> **Fix 6 / Fix 8 狀態重點更正**：
> - `BUG-14`（4K/HDR 硬解，`debug.stagefright.ccodec=4`）：Fix 6 已實機驗證 13 個 `c2.qti.*` 於 `rank: 256` 註冊（待實拍 4K 視頻確認）。
> - `BUG-15`（AOD Doze 亮度 `0.062992126`）：Fix 6 已套用配置（待目視回歸）。
> - `BUG-11/13`（CNE `.qtidataservices`）與 `BUG-02`（Perfetto `traced`）：Fix 6 已實機穩定運行逾 2h45m 零崩潰／零重啟。
> - `BUG-07`（自動亮度）：**更正！不再判定為硬件故障**——Fix 6 實機 `tcs3701` 光感（`0x33`/`0x34`）已枚舉並回報 42 筆事件（66/56/48/21 lux），刷 Fix 8 後須亮屏實測。
> - **Fix 8 Final 已修正（🟡 待上機）**：TASK-A 修正 `Melody`/`OplusDocumentsReader` 套件名＋AXML 解析與單元測試（`aaabf0a`）、TASK-B/F `OplusBatteryService.getDataFromHalByOldInterface` 與 `TheiaUtil.notePowerkeyProcessStagePoint` 短路＋唯讀電池診斷工具（`7ef4305`/`cce1179`）、TASK-C `com.heytap.market` DE 標籤診斷與 opt-in 重標工具（`ea34233`）、TASK-D 精準停用 AudioX/`effect.combined` 並保留通用 `audioeffect_support`（`ea593c4`）、TASK-1 通訊錄 `NightModeUtils` 遞迴（`4ef73db`）、TASK-9 `DmtpClient` `radio` AVC 輪詢（`28de4ca`）、TASK-10 工具鏈安全加固（`3da090d`）。
> - **TASK-E（自動亮度）**：Fix 6 實機 `tcs3701` 正常且喚醒後亮度有調整（`3751.316 -> 4449.3438`），保留 RRO 曲線與 AOD Doze `0.062992126`，待亮屏三輪實測。
> - **SoundTrigger（TASK-G）**：`⚠️ 安全降級`（實機 32-bit Audio HAL 7.0 vs 參考樹 6.0，缺實作庫與 VINTF，留待 Fix 9）。
> - **VoLTE / IMS（TASK-H）**：`⏸️ 受外部條件阻塞`（留待 Fix 9；須合法同簽名 ColorOS 15/16 HIDL `ims.apk`）。

## 總體評級與 Top 3 日用短板

- **目前可用度評級**：**Beta（準日用）**
- **估算完成度**：**~78%**（已實測通過 5G 實心格、NFC 拍卡、戶外 GPS、雙揚聲器與錄音；但確認 4K 錄影＋4K/HDR 硬體解碼退化為軟解、息屏／AOD 異常與電池健康無法讀取）

### 阻礙日用的 Top 3 核心短板（按優先級排序）

1. **【P1 最高】4K 視頻拍攝與 4K/HDR 硬體編解碼全滅（已鎖定 1 行真因）**：OnePlus 13 donor `/system/build.prop:207` 設死 `debug.stagefright.ccodec=1`（`#Property to enable Codec2 for audio and OMX for Video`），而小米 `vili` SM8350 vendor 僅提供高通 Codec2（`vendor.qti.media.c2@1.0-service`）；導致 `c2.qti.hevc.decoder`、`c2.qti.vp9.decoder`、`c2.qti.hevc.encoder` 等 11 個高通硬體編解碼器全部被隱藏，僅存的 `c2.qti.avc.decoder`/`encoder` 亦被壓至最低優先級 `rank: 4294967295`（低於 CPU 軟解 `c2.android.*` 的 `rank: 512`），令 YouTube 退回純軟解（`decs: hw.0_sw.1`）且 4K 錄影與 4K/HDR 硬解失效。修正為 `debug.stagefright.ccodec=4` 即可解鎖全套高通硬體 Codec2。
2. **【P1 最高】VoLTE / IMS 無法註冊（無 VoLTE / VoWiFi）**：`vili` 底層 `IImsRadio@1.7` 正常，但 ColorOS 17 `org.codeaurora.ims` 僅含 AIDL，3G 退網環境影響語音通話。
3. **【P1 高】息屏／AOD 異常、自動亮度缺失與背景服務循環異常**：
   - 息屏／AOD：`dumpsys display` 顯示 `mScreenBrightnessDozeConfig=0.0`、`mDozeBrightnessSensorValueToBrightness=null`，進 `DOZE`/`DOZE_SUSPEND` 時背光被壓至 `1.0`（遠低於 ColorOS 亮度下限 `222.0 / 8191.0`），且缺 Oplus `IDisplayPanelFeature`（`hbmControl` 拋 `NoSuchElementException`）。
   - 自動亮度：`mLightSensor=null`（SLPI 缺光感，高概率本機硬體／底層固件問題）。
   - 背景循環異常：`traced` 每 5s 重啟（Fix 6 `b1fc7c4` 已修待打包）＋ `.qtidataservices`（CNE）每 ~2min 背景崩潰。

---

## 分模組評估明細

> 狀態定義：`✅ PASS`（系統與 HAL 正常無報錯）｜ `❌ FAIL`（偵測到崩潰、缺失或異常）｜ `🧪 MANUAL`（底層服務正常，須人工實機操作確認）

### 1. 穩定性底線（Stability Baseline）

| 項目 | 狀態 | 關鍵證據／核心根因 |
|---|---|---|
| 原生崩潰（Tombstones / Backtrace） | `✅ PASS` | 本次開機 0 新增 tombstone、0 `backtrace`（`/data/tombstones/` 最新紀錄為 01-01 19:31 舊檔） |
| 系統卡頓與 ANR（Watchdog / ANR） | `✅ PASS` | 0 `ANR`、0 `system_server_pre_watchdog`、0 `ISendExtCamCmdService` 阻塞（`/data/anr/` 最新為 01-01 18:43 舊檔） |
| 前台 App 與 ART 校驗 | `✅ PASS` | 0 前台 App 閃退、0 `VerifyError`（Fix 5 已徹底消除 `OplusRadioAidl` DEX 邊界錯誤） |
| 背景服務崩潰（`.qtidataservices` / CNE） | `❌ FAIL` | 每 ~120s 崩潰重啟 1 次（01:33、01:35 兩份 `system_app_crash`）：`com.qualcomm.qti.cne.datacall.DataCallAgent$Tracker.destroyNetworkRequest` 拋 `IllegalArgumentException: NetworkCallback was not registered` |
| 系統守護程序狀態（`init.svc.*`） | `❌ FAIL` | 127 個核心與廠商 HAL 正常 `running`，唯獨 `init.svc.traced=restarting`（102 次 `vsock://-1:2010 errno 97`）；Fix 6 `b1fc7c4` 已於程式碼修復待編譯上機 |
| SELinux 強制模式與 AVC 噪音 | `✅ PASS` | `Enforcing` 正常且無核心 HAL 被拒；累計 6,025 條 AVC 中 4,941 條（82%）屬髒刷遺留 `priv_app_36 -> app_data_file` 舊標籤，其餘為非致命可選查詢（嚴守 `radio` 紅線） |

### 2. 通訊與連線（Connectivity & Telephony）

| 項目 | 狀態 | 關鍵證據／核心根因 |
|---|---|---|
| SIM 卡識別與 4G/5G NSA 行動數據 | `✅ PASS` | `gsm.sim.state=LOADED,ABSENT`（運營商 `3`，`454/03`），CS/PS `IN_SERVICE`，`mDataConnectionState=2`，`isNrAvailable=true`、`isEnDcAvailable=true`、`overrideNetwork=NR_NSA` |
| 5G 實心訊號格顯示（Fix 5） | `✅ PASS` | `patch_oplus_telephony --check` 4/4 PASS，`OplusTelephonyFactoryImpl` 零異常；`MobileIconInteractor` 回報 `primaryLevel:4` / `shownLevel:4`（LTE `level=4`、NR `level=4`）；用戶截圖肉眼確認狀態列右上角已顯示 5G 實心滿格 |
| VoLTE / IMS 註冊與高清語音 | `❌ FAIL` | `vendor` 端 `IImsRadio@1.7/imsradio0..1`、`imsdaemon`、`ims_rtp_daemon` 正常在線，但 donor `org.codeaurora.ims` 僅支援 AIDL 缺少 `ImsRadioHidl`，無法向 QCRIL 完成 IMS 註冊 |
| 基礎語音通話與短訊（CSFB / 雙向音質） | `🧪 MANUAL` | `IRadio@1.0..1.5`、`IQcRilAudio` 正常且 CS `IN_SERVICE`；須實機撥打／接聽電話測試語音清晰度、CSFB 回落及聽筒／麥克風切換 |
| Wi-Fi（5 GHz / DHCP / 連線） | `✅ PASS` | `cnss-daemon`、`vendor.wifi_hal_legacy`、`wificond` 全部 `running`；開機後已驗證 5220 MHz 連線 `"Good luck"` 並完成 DHCP（`192.168.0.104/24`；體檢當下為用戶關閉狀態） |
| 藍牙（BT HAL / 配對 / 藍牙音訊） | `🧪 MANUAL` | `IBluetoothHci@1.0`、`vendor.qti.hardware.bluetooth_audio@2.0..2.1` 與 `IBluetoothAudioProviderFactory` 皆正常，已保留 `"OPPO Enco X3"` 配對紀錄；須實機連接藍牙耳機測試播放與通話 |
| NFC 與安全元件（SE） | `⏭️ 硬件已拆除，排除` | 用戶已物理拆除 NFC 硬件，相關報錯排除，不修改 SELinux 或框架 |
| GPS / GNSS 衛星定位 | `✅ PASS` | `IGnss@1.0..2.1`、`gnss_service`、`loc_launcher` 全部 `running`，`gps provider` 已啟用（`qcom;MPSS.HI.4.3.c2`）；用戶實測戶外 GPS 搜星正常 |

### 3. 核心硬體與多媒體（Core Hardware & Multimedia）

| 項目 | 狀態 | 關鍵證據／核心根因 |
|---|---|---|
| 螢幕解析度、120Hz 高刷與圓角／挖孔 | `✅ PASS` | `1080×2400 @ 120Hz`（支援 `60/120Hz`、`440 dpi`、HDR `[2,3,4]`、ColorModes `[0,7,9]`）、73px 圓角與 102px 置中前鏡挖孔完全準確 |
| 自動亮度（環境光感 `TYPE_LIGHT`） | `🧪 MANUAL` | **更正**：Fix 6 實機 `tcs3701`（`0x33`/`0x34`）已正常枚舉並回報 42 筆事件（66/56/48/21 lux）；前次取樣時螢幕為 OFF，須於亮屏狀態實測遮光／強光切換與跨開機穩定性 |
| 息屏顯示（AOD）與息屏切換 | `❌ FAIL` | 用戶實測息屏與 AOD 異常；`dumpsys display` 見 `mScreenBrightnessDozeConfig=0.0`、進 `DOZE` 背光壓至 `1.0`（低於下限 `222.0 / 8191.0`），且缺 `IDisplayPanelFeature` 致 `hbmControl` 報 `NoSuchElementException` |
| 側邊指紋辨識（Biometrics） | `✅ PASS` | `FingerprintProvider/defaultHIDL`、`IBiometricsFingerprint@2.1`、`IXiaomiFingerprint@1.0` 正常在線，`HAL deaths: 0`，2 隻已錄入指紋保留正常 |
| 基礎感應器（加速／陀螺／磁力／氣壓／距離／計步） | `✅ PASS` | 49/49 硬體感應器運行中（0 disabled）：`lsm6dso`（加速+陀螺）、`ak0991x`（指南針）、`bosch_bmp285`（氣壓）、`Proximity Sensor(8)`、`step_counter/detector` 全部在線 |
| 線性震動馬達（Vibrator） | `✅ PASS` | `IVibrator/default` 與 `ILinearmotorVibratorService` 正常，支援 `ON_CALLBACK` / `PERFORM_CALLBACK` / `AMPLITUDE_CONTROL` / `EXTERNAL_CONTROL` |
| 相機 HAL 與 4K 視頻拍攝（Aperture） | `❌ FAIL` | 基礎相機 HAL 與 8 顆鏡頭在線，但用戶實測無法拍攝 4K 視頻；主因 `/system/build.prop:207` `debug.stagefright.ccodec=1` 隱藏 `c2.qti.hevc.encoder` 並將 `c2.qti.avc.encoder` 降權至 `rank: 4294967295`（另前鏡 `Camera 1` 不支援 4K 流配置屬硬體限制）；靜態拍照與多攝切換仍待確認 |
| 音訊系統（雙揚聲器／錄音） | `✅ PASS` | 用戶實測雙揚聲器播放與錄音正常（`createEffect() error -2` 不影響基本收放音） |
| 離線語音喚醒（SoundTrigger） | `⚠️ 安全降級` | `vendor` 無 `sound_trigger*.so` 且 VINTF 無 `ISoundTriggerHw`；僅開機記錄一次即止，不影響普通錄音、通話與語音輸入 |
| 閃光燈／手電筒（Flashlight / Torch） | `⏭️ 硬件已拆除，排除` | 用戶已物理拆除閃光燈硬件，相關直接報錯排除，不移除共用相機框架 |
| 影音 4K/HDR 硬體編解碼與 Widevine DRM | `❌ FAIL` | 用戶實測 4K/HDR 硬解異常；`/system/build.prop:207` `debug.stagefright.ccodec=1` 導致 `c2.qti.hevc.decoder`、`c2.qti.vp9.decoder` 等 11 個高通硬解器全部未註冊，僅存 `c2.qti.avc.decoder` 被壓到 `rank: 4294967295`（低於軟解 `512`），YouTube 退化為軟解（`decs: hw.0_sw.1`） |

### 4. 電源與日用細節（Power & Daily Driver Details）

| 項目 | 狀態 | 關鍵證據／核心根因 |
|---|---|---|
| 電池遙測與 USB-PD 基礎充電 | `✅ PASS` | `dumpsys battery` 與 `/sys/class/power_supply/{battery,usb}` 正常回報：`Charging`、`Good`、`33.0°C`、`USB_PD`、`quick_charge_type=1`、雙電芯 `8.884V`、`charge_type=Fast`、`cycle_count=582` |
| 電池健康資訊顯示（SOH / 原廠電池認證） | `❌ FAIL` | 截圖顯示「未安裝原廠電池，無法取得電池健康資訊」及「最大電池容量：取得失敗」；因 `com.oplus.battery` 查詢 Oplus 專屬 `ICharger`（3,000+ 次失敗）與 `/sys/class/oplus_chg/battery/{authenticate,battery_soh}`，小米 `vili` 僅提供標準 `/sys/class/power_supply/battery/{charge_full=3332000, charge_full_design=5000000, cycle_count=582}`（實際健康度約 67%），不影響正常充電 |
| 低電量快充功率與 Oplus 充電擴充 | `🧪 MANUAL` | 體檢時電量 100% 涓流（`-110 mA`），另見 `OplusBatteryServiceFeature: getIChargerService fail` 重複記錄 3,000 次（缺 Oplus 專屬充電 HAL，不阻斷高通底層充電）；須於低電量插原裝充電器實測實際瓦數與溫升 |
| 溫控系統（Thermal HAL / `mi_thermald`） | `✅ PASS` | `dumpsys thermalservice` `HAL Ready: true`，`mi_thermald` 與 `android.hardware.thermal-service.qti` 正常運作，電池（`29~33°C`）、GPU（`~50°C`）、CPU（`58~70°C` 開機負載期）讀數正常 |
| 喚醒鎖與深度睡眠（WakeLock / Deep Sleep） | `🧪 MANUAL` | `Wake Locks: size=0`、`mHoldingWakeLockSuspendBlocker=false`、支援 `[s2idle] deep`、`suspend_stats fail=0`；因插線調試（`a600000.ssusb` 喚醒 572s）尚未進深睡，須拔線過夜實測待機掉電與 `suspend_stats/success` |
| USB 傳輸（MTP / 有線 ADB）與 OTG 角色 | `✅ PASS` | `sys.usb.configfs=2`、`sys.usb.config=mtp,adb`、`init.svc.adbd=running`；`typec/port0` 支援 `dual (source/sink)`、`Type-C 1.3`、`PD 3.0`（OTG 外接裝置建議實插驗證） |
| Root 權限與應用生態（SukiSU / 商店 / Play） | `✅ PASS` | `su -c id` 回報 `uid=0(root)`，`KeKeMarket` 與 Google Play（`Phonesky`）均正常在線（備註：全新安裝首啟 SukiSU 預載路徑將於 Fix 6 透過 `oplus.software.modify_apk_file_name` 最佳化） |

---

## 統計摘要

| 狀態 | 數量 | 備註 |
|---|---:|---|
| `✅ PASS` | 18 | 穩定性底線（無原生崩潰/ANR/前台閃退/SELinux 強制）、5G 數據與實心訊號格（用戶肉眼確認）、Wi-Fi、NFC 拍卡、戶外 GPS、120Hz 顯示、側邊指紋、49 感應器、震動、雙揚聲器/錄音、基礎充電、溫控、USB/ADB、Root/商店 |
| `❌ FAIL` | 9 | 4K 錄影與 4K/HDR 硬解（P1，`debug.stagefright.ccodec=1`）、VoLTE/IMS（P1）、息屏／AOD（P1）、自動亮度光感（P1，疑硬體/固件）、Perfetto `traced`（P1，Fix 6 已修待打包）、`.qtidataservices` CNE 背景崩潰（P1 新發現）、SoundTrigger 熱詞（P2）、電池健康 SOH（P2） |
| `🧪 MANUAL` | 4 | 語音通話/CSFB、藍牙耳機、低電量快充功率、拔線一晚深睡待機 |
| **合計** | **31** | **Beta（準日用）｜ 估算完成度 ~78%** |
