# HANDOFF.md — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

> 最後更新：2027-01-02 13:45 HKT ｜ 實機版本：**Fix 5 (`e4d2d9f`, CI Run `53168919810`)** ｜ 日用度評估：**Beta / ~78%**（見 `CHECKLIST.md`）｜ **Fix 6 整合包待觸發 Option B 增量 CI 建置**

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
| P1（獨立風險隔離） | **VoLTE / IMS**（`org.codeaurora.ims`） | `android.uid.qtiphone` 三套件共用 OnePlus `platform` 簽名（`E4980240...BF9E`），禁止直接混換 Infinity-X APK；僅考慮取官方同簽名 ColorOS 15/16 HIDL `ims.apk` 並先以 `dex2oat64 --compiler-filter=verify` 驗過後再單獨評估。 |
| P1（外部硬體／固件） | **自動亮度（`TYPE_LIGHT`）**（Issue E） | Infinity-X 原裝內核對照仍缺 8 個光感、A/B 底層分區一致、BU27030 I2C bus 2 `ADDR_NACK`；移出 port 修補範圍，待原廠完整固件對照拍板。 |
| P2 | **電池健康 SOH 顯示**（`BUG-04`） | `com.oplus.battery` 查缺席的 Oplus `ICharger` / `/sys/class/oplus_chg/battery/`，實際標準 sysfs 健康度約 67%（`cycle_count=582`），不影響基礎充電。 |
| P2 | **SELinux 殘餘 AVC / SoundTrigger / 建置工具健壯性** | 見 `TASKS.md`（`TASK-2`/`TASK-3`）與 `diag/bug_report.md`（`OTA-01` 注意 `ZERO=6`/`MOVE=2`、`OTA-02`、`BUILD-01/02`、`FLASH-04` CI 補 `mke2fs`、`CI-02` 分卷數）。 |
| 待實機手測 | 語音通話/CSFB、藍牙耳機、低電量快充瓦數、拔線過夜深睡 | 待用戶方便時實測回報。 |

## 4. 下一步行動

1. 觸發 Fix 6 Option B 增量 CI：
   `gh workflow run build-rom.yml -f mode=incremental -f targets=system,system_ext,product -f build_super=true -f publish_release=false`
2. CI 完成後核驗 `dev-test-v1` 的 `BUILD_REVISION.txt`、parts 與 `super.img` SHA-256、sparse magic `0xED26FF3A`。
3. 經用戶確認後入 FASTBOOT 髒刷 `super.img`（不加 `-w`、不動高危分區），實機回歸：**4K 錄影＋4K/HDR 硬解（`c2.qti.hevc/vp9` 枚舉）、息屏／AOD 亮度、Perfetto `traced` `running`、CNE 零崩潰、側邊指紋與 5G 訊號無回歸**。
4. 全數實機關鍵項目 PASS 後，先刷新 `built-baseline-v1` 再評估正式發布 `v1.0.0`（保留 `README.md` WIP 提示直至驗收完畢）。
