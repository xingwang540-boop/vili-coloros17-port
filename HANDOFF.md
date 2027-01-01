# HANDOFF.md — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

> 最後更新：2027-01-01（Fix 4 提交建置中；實機目前為 Fix 3 `3a72dce`，CI Run `53121231707`）

## 1. 當前進度與實機狀態

- **實機版本**：`vili`（`c543703f`）運行 Fix 3（`3a72dce`），零 App Crash、零 ANR。
- **已實機驗證通過（Fix 1–3）**：
  - 螢幕 1080×2400 @ 120Hz、73px R 角、84px 挖孔、102px 狀態列置中對齊。
  - 側邊指紋（`accept: 1, HAL deaths: 0`）、OPPO 應用商店直裝（`KeKeMarket`）、Wi-Fi 6、藍牙、NFC、8 鏡頭 + Aperture、喇叭／聽筒、震動、GPS、電池快充、ThermalHAL（~46–49°C）、SukiSU Nova、Google Play。
- **Fix 3 全面體檢新發現**：
  - **Issue D（5G 空心格）真因**：`OplusRadioAidl.registerForOplusRadioServiceCallback()` 未捕獲 `SecurityException`，導致 `OplusTelephonyFactoryImpl.<init>()` 拋出 `InvocationTargetException`，`OplusServiceStateTrackerImpl` 從未運行，`mOEMLevel_0/1` 永久為 `0,0`。
  - **開機有線 USB ADB 失效真因**：`init.usb.configfs.rc` 在 `sys.usb.configfs=2` 下漏了 `mtp,adb`／`ptp,adb`／`rndis,adb`／`midi,adb` 的 `start adbd`。
  - **開機 15s `system_server_pre_watchdog` 真因**：`libcsextimpl.so` `sendExtRegister` 對缺失 `ISendExtCamCmdService/default` 循環 312×100ms，堵死 `WindowManagerService.main()`。
  - **61k+ AVC 刷屏**：`vendor_hal_perf_default`、`system_server`、`surfaceflinger` 等狂刷缺失 OnePlus HAL 查詢，沖爆開機頭 30s `sensors-hal` 日誌；另見 `init` 讀 `/mnt/vendor/my_*` lnk_file 與 `mi_thermald` `property_socket` 拒絕。
  - **VoLTE / IMS 未註冊（暫緩至 Fix 5）**：`org.codeaurora.ims` 僅支援 `ImsRadioAidl`（`vili` `imsdaemon` 為 HIDL `IImsRadio@1.0..1.7`），且與 OnePlus 系統共享 `sharedUserId="android.uid.qtiphone"` 簽名，不能直接覆蓋 Infinity-X `ims.apk`。

## 2. Fix 4 改動檔案（已通過本地 `py_compile` / `--check` / 冪等 / LF 檢查）

- `tools/patch_oplus_telephony.py`：新增 stub `OplusRadioAidl.registerForOplusRadioServiceCallback()` 與 `OplusRadioAidl.initOplusRadio()` 為 `return-void`（零 SELinux 降級）。
- `tools/patch_camera_ext_waits.py`（新增）：BTI 安全 `return 0` stub `libcsextimpl.so` 的 `sendExtRegister` / `sendExtUnRegister` 並移除 `.fsv_meta`。
- `tools/build_rom.sh` & `tools/verify_rom_offline.py`：接入 `patch_camera_ext_waits.py`、stale `.fsv_meta` 檢查與 `zz_vili_port.rc` `configfs=2` 校驗。
- `init/zz_vili_port.rc`：補齊 `sys.usb.configfs=2` 下 `mtp,adb`、`ptp,adb`、`rndis,adb`、`midi,adb` 啟動 `adbd`。
- `sepolicy/vili_sepolicy.cil`：補 `(allow init mnt_vendor_file (lnk_file (read)))` 與 16 條精準 `dontaudit`（嚴守紅線，絕無 `radio` 規則）。

## 3. 剩餘問題

- **Issue E — 自動亮度（`mLightSensor = null`）**：用戶確認 MIUI / Infinity-X 時期正常。Fix 3 已 100% 排除感應器相關 SELinux 拒絕；待 Fix 4 止血 61k AVC 刷屏＋修好開機有線 ADB 後，開機直抓頭 30s `sensors-hal` 日誌定位 `tcs3701` / `bu27030`。
- **New Bug 2 — VoLTE / IMS HIDL（Fix 5）**：需評估移植 HIDL `IImsRadio` 相容方案（注意 `sharedUserId` 簽名約束）。

## 4. 下一步行動

1. **Option B 增量 CI 打包 Fix 4**：`mode=incremental`、`targets=system,system_ext,product`（不可略過 `system`，因 `built-baseline-v1` 早於 Fix 3）、`build_super=true`、`publish_release=false`。
2. 下載並驗證 `dev-test-v1` `super.img`（`BUILD_REVISION.txt` + parts/super SHA-256 + sparse magic `0xed26ff3a`）。
3. **經用戶確認後**入 FASTBOOT 髒刷 `super.img`，驗證 5G 實心格、開機有線 ADB、開機無 15s 卡頓，並立即抓取 `t=0..30s` `sensors-hal` 開機日誌追查 Issue E。
4. 全數實機 PASS 後才刷新 `built-baseline-v1` 並發布正式 `v1.0.0`。
