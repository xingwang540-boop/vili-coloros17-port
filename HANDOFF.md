# HANDOFF.md — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

> 最後更新：2027-01-02（實機 Fix 4 `6af17ef`；Fix 5 CI Run `53168919810` 已成功並更新 `dev-test-v1`（`source_rev=e4d2d9f`）；已完成 Perfetto `traced` 真因定位與 Fix 6 候選修復 `b1fc7c4`，實機 runtime 驗證 PASS；Issue E 移出 Fix 5）

## 1. 當前進度與實機狀態

- **實機版本**：`vili`（`c543703f`）運行 **Fix 4 (`6af17ef`)**，有線 USB ADB 正常直連、零 App Crash、零 ANR、開機無 15s 卡頓。
- **Fix 4 實機驗證結果**：
  - **開機有線 USB ADB（New Bug 1）— PASS**：`c543703f device`、`init.svc.adbd=running`、`sys.usb.configfs=2`、`sys.usb.config=mtp,adb`、`current_functions_applied=true`。
  - **開機 15s `system_server_pre_watchdog`（New Bug 3）— PASS**：本次開機 dropbox 零新增 `pre_watchdog`，`libcsextimpl.so` 零 `ISendExtCamCmdService` 重試循環。
  - **AVC 刷屏清理（New Bugs 4–6）— PASS**：由 61,000+ 降至 4,444 條（其中 3,096 條為髒刷遺留 `com.heytap.market` `app_data_file` 舊 context，其餘僅 ~1,300 條），成功完整保留 `t=0..42s` 36.3 MB 開機 logcat。
  - **Fix 1–3 無回歸 — PASS**：側邊指紋（`FingerprintProvider/defaultHIDL`, `HAL deaths: 0`, `count: 2`）、OPPO 應用商店直裝（`KeKeMarket` 權限全 `granted=true`）、螢幕 1080×2400 @ 120Hz、73px R 角、102px 置中挖孔皆正常。
- **Issue D（5G 空心格）殘留原因已鎖定並完成實機 ART 驗證**：
  - Fix 4 `tools/patch_oplus_telephony.py` 僅覆寫 4-byte 指令 `const-string v0, string@XXXX`（`1a 00 XX XX`）嘅頭 2 bytes 為 `0e 00`（`return-void`），殘留尾 2 bytes `XX XX` 被 ART 誤解碼引發 `VerifyError`（`register index out of range (12 >= 5)` 與 `'try' block starts inside an instruction (7)`），令 `OplusTelephonyFactoryImpl.<init>()` 仍失敗。
  - 改為覆寫完整 4 bytes `0e 00 00 00`（`return-void; nop`），已直接用實機 `/apex/com.android.art/bin/dex2oat64 --compiler-filter=verify` 做雙盲對照實測：舊包復現完全相同 2 項 `VerifyError`，新 4-byte 補丁 **0 Verification Error（411ms PASS）**。
- **Perfetto `traced` 每 5s 重啟（原 HANDOFF P1）真因已鎖定並實機驗證（Fix 6 候選）**：
  - 過濾 logcat 顯示循環：`host_impl.cc:163 Failed to create vsock://-1:2010 (errno: 97, Address family not supported by protocol)` → `service.cc:225 Failed to start the traced service` → `exited with status 1`。
  - 真因：ColorOS donor `/product/etc/build.prop:89` 寫死 `traced.relay_producer_port=vsock://-1:2010`，`traced` 因而建立 vsock relay listener；但 `vili` 5.4 內核 `/proc/config.gz` 為 `# CONFIG_VSOCKETS is not set`，`AF_VSOCK` 回 `EAFNOSUPPORT`，令 `ServiceIPCHost::Start()` 失敗。
  - 實機驗證：`su -c 'setprop traced.relay_producer_port ""; stop traced; start traced'` 後 `init.svc.traced=running`、`/dev/socket/traced_{producer,consumer}` 建立、`perfetto --query` 回 `Service: Perfetto v54.0`、`traced_probes` 記錄 `Connected to the service`、無相關 AVC。（此 `setprop` 僅 runtime，重開機失效；正式修復已寫入建置腳本。）
  - 修復（已寫入，待建置）：`tools/build_rom.sh` product `build.prop` 的 `drop_prefixes` 加入 `traced.relay_producer_port=`；`tools/verify_rom_offline.py` product 檢查新增拒絕任何非空 `traced.relay_producer_port=` 行。
- **Issue E（自動亮度 / `TYPE_LIGHT(5)`）完整開機 `sensors-hal` 日誌已捕獲**：
  - `sensors-hal` (`sensors.ssc.so`) 確認讀到 `hwversion=vili`、`product_name is vili`、`sku=viligl`、`non_default_sensor_discovery is enabled`，且從 `/mnt/vendor/persist/sensors/sensors_list.txt` 明確要求 8 個光感相關感應器，但等足 15s 後全數逾時缺席：`Aod`、`NonUi`、`ambient_light`、`ambient_light_back`、`ambient_light_cal_strm`、`cct_front`、`cct_front_strm`、`oem13_light_smd`（其餘 47 個 SLPI 感應器正常上線）。
  - `sscrpcd` 正常開啟全部 `tcs3701_*` / `bu27030_*` registry 與 config JSON，零檔案報錯、零 SELinux 拒絕；實機 `/proc/config.gz` 與工作中的 `vili_running.config` 僅差 1 項（`CONFIG_KPM=n`），`dtbo.img` 與 Infinity-X 4.2 byte-for-byte 相同。
  - Root 只讀體檢已核對 `dmesg`、registry 檔案與現行感應器枚舉，詳見第 2 節。
  - **用戶 2027-01-02 追加排查**：記憶體開入 Infinity-X 4.2 原裝內核（swiitchOFF）→ 仍 49 感應器、同樣缺 8 個光感 → 排除 SukiSU 內核；A/B 槽 15 個底層分區（`aop`/`devcfg`/`qupfw`/`modem`/`dsp`/`tz`/`xbl`/`abl`…）SHA-256 一致 → 排除切槽固件差異；SLPI 偵測 `tcs3701`（0x39）與 `bu27030_back`（0x38）ADDR_NACK。
  - **Registry 原檔覆核（修正兩個前提）**：(1) 光感候選晶片為 ROHM BU27030 @ **I2C bus 2 / 0x38**（`sm8350_bu27030_0.json` 與 `_back.json` 同位址、同 IRQ 67，係同一粒晶片的兩個驅動變體，並非前後兩粒）；`tcs3701`（**bus 5** / 0x39）、`tcs3408`（bus 2 / 0x29）、`tmd3719` 為替代料 BOM，NACK 屬正常雜訊，不能單獨當故障證據。(2) 正常出數據的感應器**不在 bus 2**：`ak091x` 在 bus 4、`bmp285`/`sx932x`/`sx933x`/`bu52053nvx` 在 bus 5、`lsm6dso` 為 SPI bus 3 → bus 2 本身健康與否未被證明。全部 SLPI 感應器共用 `/pmic/client/sensor_vddio`，bus 4/5 正常 → 電軌已開。
  - **覆核結論**：ADDR_NACK 只剩 (A) 晶片／排線斷路 或 (B) SLPI I2C2 pinmux／時鐘（`devcfg` ↔ vendor SLPI 韌體配對）；兩者皆非 ColorOS 軟體可造成，若本機實為 TCS3701（bus 5 已證健康）則 (A) 幾乎確定。**Issue E 移出 Fix 5 範疇，不再投入 port 側修補**。**唯一決定性測試**：同機刷回原廠完整固件或開 Infinity-X → `dumpsys sensorservice | grep -i light`；有 → 重開案（固件配對），無 → 確認硬體。
  - **量測注意**：`adb shell getprop` 讀不到 `vendor_sensors_prop`（shell 無 file read 權限），`persist.vendor.sensors.*`「看似未設」是假象；VINTF 唯一 sensors HAL 為 AIDL v3 `android.hardware.sensors-service.xiaomi-multihal`（`hal_sensors_default`），`zz_vili_port.rc` 的 `persist.vendor.sensors.*` setprop 與對應 sepolicy 保留即可。另 ColorOS `DisplayDeviceConfig` 為 `<config.xml>` 預設、`mAmbientLightSensor` type/name 皆空，日後 HAL 真有 TYPE_LIGHT 時需先驗證 DPC 查找邏輯（可能要補 displayconfig XML）。

## 2. Fix 4 Root 只讀體檢

- `adb devices -l` 顯示 `c543703f device`，`su -c id` 回報 `uid=0(root)`，SELinux 為 `Enforcing`。取樣時開機約 81 分鐘。最新 tombstone（19:31 `sigcheck`）及 ANR（18:43 舊 `system_server` pre-watchdog）均早於本次開機。今次未見 App crash、ANR 或核心 HAL 重啟循環。
- 已確認 1080×2400 @ 120 Hz、HIDL 指紋成功認證且 `HAL deaths: 0`、觸控枚舉、已完成的震動事件、前後鏡頭及 4 個公開相機 ID、AOSP 音訊路由、Wi‑Fi 已連線、Bluetooth/NFC 已啟用、5G NSA、GNSS HAL、基本充電與 Thermal HAL。未實測實際通話、音訊收發、藍牙耳機、拍攝、NFC 讀卡、GPS 定位、低電量快充、離線待機耗電或 AOD 畫面。

| 優先級 | 功能與關鍵證據 | 對應位置及後續 |
|---|---|---|
| P0 | 本次取樣未見符合條件的核心崩潰、關鍵 HAL 循環重啟或核心硬體完全失效。 | 保留實機功能回歸門檻。 |
| P1 | 5G 訊號格。實機兩個 `OplusRadioAidl` 方法開頭仍為 `0e005d7b`、`0e00b44c`。`NR_NSA` 時 LTE 主訊號 level 4。 | `tools/patch_oplus_telephony.py` 已修正完整 4 bytes，待 Fix 5 建置與 UI 回歸。 |
| P1 | 自動亮度。`mLightSensor=null`。`wait_for_mandatory_sensors` 仍漏 `ambient_light`、`ambient_light_back`。Root 確認 SLPI ready、兩個 platform registry 檔存在且 HAL 可開啟。未見直接相關的 sensor AVC。 | 見第 1 節覆核結論：高概率硬體／固件層（bus 2 上無其他在線裝置可佐證），已移出 Fix 5；待原廠完整固件或 Infinity-X 對照（`dumpsys sensorservice \| grep -i light`）拍板。 |
| P1 | VoLTE／IMS。`registerMmTelCapabilityCallback: registration failed, no ImsService available`，vili `IImsRadio@1.0..1.7` 已註冊。 | `system_ext/priv-app/ims/ims.apk`（建置輸入）。以既有簽名要求下的 HIDL 相容方案配對並驗證 IMS 註冊與通話。 |
| P1 | Perfetto。`init.svc.traced=restarting`，每約 5s `exited with status 1`；過濾 logcat 確認 `host_impl.cc:163 Failed to create vsock://-1:2010 (errno: 97)` → `service.cc:225 Failed to start the traced service`。真因為 donor `/product/etc/build.prop:89` 的 `traced.relay_producer_port=vsock://-1:2010` 對上 vili 內核 `CONFIG_VSOCKETS=n`。實機清空該 prop 重啟 `traced` 後 `running`、`perfetto --query` PASS。 | `tools/build_rom.sh`（drop `traced.relay_producer_port=`）與 `tools/verify_rom_offline.py` 已加入 Fix 6 候選修復，待下一次增量建置與實機回歸。 |
| P1 待實測 | SoundTrigger、音效／codec。`Modules have not yet been enumerated`，未見 SoundTrigger HAL 或 VINTF 項目。`createEffect() error -2`（282 條），另見 Codec2 config 失敗，但已觀察到 AVC／HEVC／Vorbis 軟體解碼器。 | `tools/patch_services_soundtrigger.py` 及 `tools/build_rom.sh` 音訊配置。分別測試熱詞、錄放音及硬解，再按模組／effect UUID 處理。 |
| P1 待實測 | AOD。`enableLTPOAod`／`hbmControl` 回報 `NoSuchElementException`，doze 事件有記錄。 | `overlays/ViliFrameworkOverlay` 與 `tools/patch_vili_vendor_hals.py`。用熄屏畫面確認 AOD，再查缺少的 donor 顯示擴充。 |
| P1 反覆報錯 | Oplus 充電擴充。`getIChargerService fail`（737 條），基本充電／電池狀態可讀。100% 電量下無法驗證快充。 | 電源擴充及 `tools/build_rom.sh` 整合。先驗證低電量實際快充，再為缺失擴充加入相容處理。 |
| P2 | SELinux。舊 `com.heytap.market` 標籤的 `dir { search }` AVC 最多（5,555 條記錄），另見 Perf2 查詢和 `radio` 查找 `IFactory`／`IAtFwd` 遭拒。未見拒絕造成核心 HAL 掛掉。 | `sepolicy/vili_sepolicy.cil`。保留 `radio` 紅線，重測商店舊資料行為，再評估精準標籤遷移與可選服務查詢。 |
| P2 | 選用元件。`dlopen failed` 涉及 `libted_regex.so`、`libeglextimpl.so`，本次未見相關程序崩潰。 | donor MMS／媒體元件與 `tools/build_rom.sh`。只在重現功能問題後處理。 |

## 3. Fix 5 / Fix 6 修復與下一步

1. Fix 5 首項修復已提交 `e4d2d9f`：`tools/patch_oplus_telephony.py` 將兩個 4-byte `const-string` 完整覆寫為 `return-void; nop`，既有 Fix 4 半寫入副本可原地遷移，`--check` 會先拒絕舊版；`tools/build_rom.sh` 已清除該 JAR 對應 preopt 和 `.fsv_meta`。`py_compile`、實機 JAR 副本 `--check`、還原 donor 指令、重複套用、ZIP 完整性、精準 byte 範圍、LF 檢查及實機 `dex2oat64 --compiler-filter=verify --abort-on-hard-verifier-error` 對照（Fix 4 狀態 1、候選狀態 0）均 PASS。
2. Fix 5 CI 增量建置已完成：Run `53168919810`（`mode=incremental`、`targets=system,system_ext,product`、`build_super=true`、`publish_release=false`）結論 **success**（21m18s）。`dev-test-v1` 已更新為 `source_rev=e4d2d9f76bfc54b32965c4792680db5236bace3b`，`super.img` SHA-256 `7b2949884786a918e596490e34d994f522847b2a3b9de56885cf48fa1800d2b2`，parts 共 4 個（`super_test.tar.zst.part-00..03`）。本機尚未下載合併與刷機。
3. Fix 6 候選修復（Perfetto）：已修改 `tools/build_rom.sh`（product `build.prop` 過濾 `traced.relay_producer_port=`）與 `tools/verify_rom_offline.py`（product 檢查拒絕非空值）。已通過 `py_compile`、`bash -n`、模擬過濾與 LF 檢查；實機以 runtime `setprop` 驗證 `traced` running 與 `perfetto --query` 正常，尚未建置上機。
4. 下一步：待 Fix 5 CI 完成後下載並驗證 `dev-test-v1` 的 `super.img`（`BUILD_REVISION.txt` + parts/super SHA-256 + sparse magic `0xed26ff3a`）；經用戶確認後入 FASTBOOT 髒刷，實測 5G NSA／LTE 訊號格及 telephony 初始化。其後以相同增量參數建置 Fix 6（含 Perfetto 修復）並回歸 `init.svc.traced=running`、`perfetto --query`，再按優先級處理剩餘問題。
5. 全數實機 PASS 後刷新 `built-baseline-v1` 再發布正式 `v1.0.0`。
