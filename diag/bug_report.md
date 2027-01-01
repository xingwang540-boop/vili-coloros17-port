# Bug Report — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

> 取樣時間：2027-01-02 01:19–01:21（GMT+8）
> 取樣裝置：`c543703f`（`product:vili`、`model:2107113SG`、`PJZ110_17.0.0.103(CN01)`、Android 17 / SDK 37）
> 執行狀態：`sys.boot_completed=1`、`uptime≈1882s`（約 00:48 開機）、`SELinux=Enforcing`、`su -c id` = `uid=0(root)`
> 實機版本：**Fix 4 (`6af17ef`)**（logcat 仍見 `OplusRadioAidl` `VerifyError`，確認尚未刷入 Fix 5 `e4d2d9f`）
> 方式：全程只讀（`adb shell` + `su`），所有 logcat / dmesg / dumpsys 均先 `grep` / `sed` / `sort -u` / `head` 過濾，未重啟、未刷機。取樣中途裝置曾離線（約 01:21），部分無線／相機／音訊 dumpsys 未完成。

## P0（核心崩潰／關鍵 HAL 循環／系統 watchdog）

- **本輪未發現 P0 級問題。**
  - 近 5000 行 logcat 無 `AndroidRuntime` FATAL crash 或 `ANR in`；`getprop | grep init.svc` 無 `restarting` / `stopping` 服務（`traced` 已於 01:10 以 runtime `setprop` 手動修復，見 BUG-02）。
  - `/data/system/dropbox` 最新項目：`SYSTEM_BOOT@…`（00:48，本次開機）；最新 tombstone 為 2027-01-01 19:31、最新 `system_server_pre_watchdog` 為 2027-01-01 18:43，均早於本次開機。
  - 健康基準：顯示 1080×2400 @ 120 Hz、R 角 73px、挖孔 102px、密度 440；指紋 `FingerprintProvider/defaultHIDL`、`count: 2`、`HAL deaths: 0`；49 個感應器全部 `running`；電池 100%、AC 供電、30.0°C。

## P1（功能缺失／高頻報錯）

### BUG-01 — 5G 訊號格（Oplus telephony `VerifyError`，Issue D）
- 實機仍運行 Fix 4 半寫入 stub，`OplusTelephonyFactoryImpl.<init>()` 初始化失敗：
  ```
  W System.err: Caused by: java.lang.VerifyError: Verifier rejected class com.oplus.internal.telephony.OplusRadioAidl: void com.oplus.internal.telephony.OplusRadioAidl.initOplusRadio(): [0xFFFFFFFF] register index out of range (12 >= 5)
  W System.err:  void com.oplus.internal.telephony.OplusRadioAidl.registerForOplusRadioServiceCallback(): [0xFFFFFFFF] 'try' block starts inside an instruction (7) (declaration of 'com.oplus.internal.telephony.OplusRadioAidl' appears in /system_ext/framework/oplus-telephony-common.jar)
  E ServiceManager: 	at com.oplus.internal.telephony.OplusTelephonyFactoryImpl.<init>(OplusTelephonyFactoryImpl.java:92)
  ```
- 現況：`dumpsys telephony.registry` 顯示 LTE `IN_SERVICE`、`CellSignalStrengthLte level=4`、`isNrAvailable=true`；Fix 5 修補已提交 `e4d2d9f` 並完成 CI 建置（`dev-test-v1` `source_rev=e4d2d9f`），**尚未刷機驗證**。

### BUG-02 — Perfetto `traced` 每 5 秒重啟
- logcat 全 buffer 共 **267** 次 `Failed to start the traced service`，根因為 donor `/product/etc/build.prop:89` 的 `traced.relay_producer_port=vsock://-1:2010` 對上 vili 5.4 內核 `# CONFIG_VSOCKETS is not set`：
  ```
  E perfetto:        host_impl.cc:163 Failed to create vsock://-1:2010 (errno: 97, Address family not supported by protocol)
  E perfetto:          service.cc:225 Failed to start the traced service
  ```
- 現況：Fix 6 修補已提交 `b1fc7c4`（`tools/build_rom.sh` drop prop、`tools/verify_rom_offline.py` 檢查），**尚未建置上機**。本機 runtime `setprop traced.relay_producer_port ""` + `stop/start traced` 後 `init.svc.traced=running`、`perfetto --query` 回 `Service: Perfetto v54.0`、`traced_probes` 已連線；重開機後會復發。

### BUG-03 — VoLTE／IMS 未註冊
- logcat 全 buffer 共 **51** 次 `no ImsService available`；已安裝套件僅 `org.codeaurora.ims`、`vendor.qti.imsdatachannel`：
  ```
  W Telephony: registerMmTelCapabilityCallback: registration failed, no ImsService available. Exception: code: 1
  ```
- 現況：vili 端為 HIDL `IImsRadio@1.0..1.7`（HANDOFF 既有記錄），`org.codeaurora.ims` 僅支援 `ImsRadioAidl`，且 `ims.apk` 受 `sharedUserId="android.uid.qtiphone"` 簽名約束，需 HIDL 相容方案。

### BUG-04 — Oplus 充電擴充反覆失敗
- logcat 全 buffer 共 **3653** 次 `getIChargerService fail`（約每 3 秒重複）：
  ```
  D OplusBatteryServiceFeature: getIChargerService fail
  D OplusBatteryServiceFeature: failed to get ICharger service
  ```
- 現況：基本充電／電池狀態正常（`AC powered: true`、`level: 100`、`temperature: 300`）；因電量 100% 無法驗證低電量快充，需實測後再決定是否補相容 stub。

### BUG-05 — 音效 effect 建立失敗／SoundTrigger 異常
- logcat 全 buffer 共 **620** 次 `createEffect() error -2`（約每 3 秒重複），另有 SoundTrigger 參數錯誤：
  ```
  W AudioFlinger: createEffect() error -2 from getEffectDescriptor
  E soundtrigger: audio_extn_sound_trigger_set_parameters: str_params NULL
  ```
- 現況：本輪 buffer 未見 `Modules have not yet been enumerated`（HANDOFF 既有記錄）；音訊實際收放音／硬解尚未實測。

### BUG-06 — AOD 顯示擴充（待實測）
- 本輪 buffer 見 `hbmControl` **7** 次、`enableLTPOAod` 0 次；HANDOFF 既有記錄為 `enableLTPOAod`／`hbmControl` 回報 `NoSuchElementException`。
- 現況：尚未以熄屏畫面確認 AOD 實際行為，需先實測再查缺少的 donor 顯示擴充。

### BUG-07 — 自動亮度 `TYPE_LIGHT` 缺席（已判定硬體／固件層，非 port 範疇）
- `dumpsys sensorservice` 顯示 `Total 49 h/w sensors, 49 running`，但 grep `ambient_light|light` 無任何光感項目（僅 `Proximity Sensor`）：
  ```
  Total 49 h/w sensors, 49 running 0 disabled clients:
  0x01000001) Proximity Sensor          | xiaomi Inc.     | ver: 1 | type: android.sensor.proximity(8)
  ```
- 現況：依 HANDOFF 覆核，SLPI 偵測 BU27030 @ I2C bus 2 / 0x38 `ADDR_NACK`，已移出 port 側修補；待原廠完整固件或 Infinity-X 對照 `dumpsys sensorservice | grep -i light` 拍板。

## P2（SELinux 殘餘、日誌刷屏、選用元件）

### BUG-08 — SELinux AVC 殘餘（本輪聚合）
- 依 `scontext → tcontext / tclass` 聚合（`sort | uniq -c | sort -rn`，不含 shell 自身查詢）：
  ```
  9  setsched | src=system_server | tgt=priv_app | cls=process
  5  search | src=mmlistservice | tgt=mediaprovider_app | cls=dir
  4  search | src=radio | tgt=priv_app | cls=dir
  4  dac_read_search / dac_override | src=nandswap | tgt=nandswap | cls=capability
  2  find | untrusted_app | vendor.oplus.hardware.cryptoeng.ICryptoeng/default | default_android_service (dmesg)
  1  find | platform_app | vendor.oplus.hardware.displaypanelfeature::IDisplayPanelFeature | default_android_hwservice
  1  find | priv_app_36 | vendor.qti.hardware.perf::IPerf | vendor_hal_perf_hwservice
  ```
- 注意：`radio` 規則嚴禁授予 `vendor_hal_factory_aidlservice` 或 `default_android_service`（AGENTS.md 紅線）。

### BUG-09 — `DmtpClient` 日誌刷屏
- logcat 全 buffer 共 **655** 次（約每 3 秒重複）：
  ```
  D DmtpClient: bindCommCenterDaemon ejava.util.NoSuchElementException
  ```
- 現況：D 級日誌，未見引發 crash 或功能中斷，屬缺失 OnePlus `CommCenter` 服務的查詢噪音。

### BUG-10 — 選用元件 `dlopen` 失敗（HANDOFF 既有，本輪未重現）
- 涉及 `libted_regex.so`、`libeglextimpl.so`；本輪未見相關程序崩潰，僅在重現功能問題後處理。

## 未完成取樣項目
- 裝置於 01:21 左右離線（可能正由其他工具／agent 刷機或重啟），本輪未能完成 `dumpsys wifi`、`nfc`、`media.camera`、`media.audio_flinger`、`location` 的過濾檢查；Wi-Fi／藍牙／NFC／相機／GNSS 狀態沿用 HANDOFF 既有 Fix 4 記錄，待裝置重新上線後補測。
