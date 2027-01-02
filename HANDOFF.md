# HANDOFF.md — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

> 更新於 2027-01-02 14:27 HKT。實機仍為 Fix 5 `e4d2d9f`。Fix 6 整合映像已下載及校驗，待用戶確認上機。

## 本輪建置與交接

- 最新 Option B Run [53257206420](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53257206420) 成功，`source_rev=5b67ea4d45ffb6101ce9c38df225f6f63fe7c2a3`。重建 system、system_ext、product，沿用 vendor，產物發布到 `dev-test-v1`。
- 本機映像 `ROM_成品_一鍵刷機包/Fix6-5b67ea4/super.img` 為 7,510,641,400 bytes，SHA-256 `dafc04a1b1f7ee360a7037301afb01e45d519e904350392b8b059c52f94ee2ae`。已核對 GitHub asset digest、四個分卷、完整映像摘要、214 個 sparse chunks、magic `0xED26FF3A` 與展開容量 9,126,805,504 bytes。
- 最新 CI 的屬性檢查有 2,472 項、0 衝突。新增 CIL 規則均有保留，`secilc -c 31/32/33` 與三個新分區的 `fsck.erofs` 通過。Windows release 打包及合併器於本機測試。這次 CI 產物為內部映像。
- `82e3fd5` 的 Option B Run [53256073487](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53256073487) 已成功。後續 `4178ef6` 修正 OTA ZERO(6)、拒絕 MOVE(2) 與越界、驗證分區 SHA-256。`2b3a9b9` 統一 targets、修正相對校驗路徑與 Windows 分卷讀取，並固定 Platform-Tools 37.0.3 及 mke2fs 雜湊。`5b67ea4` 只為兩條 Qualcomm Perf 查詢加入 dontaudit，整合映像由 [53257206420](https://github.com/xingwang540-boop/vili-coloros17-port/actions/runs/53257206420) 建置。
- FLASH-01 的假 fastboot 測試通過。CNE 和 Codec2 的 XML／prop 原地修改、重跑與 `--check` 均通過。兩個 RRO 已重新編譯及驗簽。合成 OTA 測試覆蓋四種可用操作，以及 MOVE、DISCARD、越界、資料外溢和摘要不符。PowerShell 5.1 解析、1／3／5 卷、缺卷、重複、路徑格式及損壞拒絕均通過。Windows 工具可離線建立 16 MiB ext4 測試檔。
- 指紋採用巢狀資源。實機 target 外層引用是 `0x0d010008`，以 overlay 自身套件查 helper 可讀到 display ID、1080、915、200。idmap 警告來自嘗試將 helper 亦列作 target override。框架的 AIDL 路徑用 `getResourceId` 讀外層，攤平會破壞其合約。候選映像的資源與側指紋仍待上機回歸。
- CNE 實機 `--check` 顯示 UID 10119 已列入，package grant=missing。普通 vendor app 的實際授權由 UID 後備完成。實機 14:01 證實 PID 7025 已註冊行動 IMS request 1470，程序運行逾 11 小時。PID 23170 在 01:35:29 請求失敗後，於 02:16:43 出現一次相同 teardown 崩潰。仍需於新映像開機後觀察首個請求、回調釋放及 VoLTE，商店舊資料標籤另行跟進。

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
| P1（獨立風險隔離） | **VoLTE / IMS**（`org.codeaurora.ims`） | `android.uid.qtiphone` 三套件共用 OnePlus `platform` 簽名（`E4980240...BF9E`），禁止直接混換 Infinity-X APK；僅考慮取官方同簽名 ColorOS 15/16 HIDL `ims.apk` 並先以 `dex2oat64 --compiler-filter=verify` 驗過後再單獨評估。 |
| P1（外部硬體／固件） | **自動亮度（`TYPE_LIGHT`）**（Issue E） | Infinity-X 原裝內核對照仍缺 8 個光感、A/B 底層分區一致、BU27030 I2C bus 2 `ADDR_NACK`；移出 port 修補範圍，待原廠完整固件對照拍板。 |
| P2 | **電池健康 SOH 顯示**（`BUG-04`） | `com.oplus.battery` 查缺席的 Oplus `ICharger` / `/sys/class/oplus_chg/battery/`，實際標準 sysfs 健康度約 67%（`cycle_count=582`），不影響基礎充電。 |
| P2 | **SELinux 殘餘 AVC / SoundTrigger / 建置工具健壯性** | 見 `TASKS.md`（`TASK-2`/`TASK-3`）與 `diag/bug_report.md`（`OTA-01` 注意 `ZERO=6`/`MOVE=2`、`OTA-02`、`BUILD-01/02`、`FLASH-04` CI 補 `mke2fs`、`CI-02` 分卷數）。 |
| 待實機手測 | 語音通話/CSFB、藍牙耳機、低電量快充瓦數、拔線過夜深睡 | 待用戶方便時實測回報。 |

## 4. 下一步行動

1. 用戶確認後，按 AGENTS.md 的保留資料流程刷入已校驗的 `super.img`。
2. 回歸 `traced=running` 與 `perfetto --query`、CNE 請求／釋放及開機後至少 3 分鐘的崩潰、`c2.qti.hevc/vp9` 與後鏡 4K 錄影、AOD、側指紋及 5G 訊號格。
3. 實機關鍵項目通過後，再刷新 `built-baseline-v1` 並評估正式發布 `v1.0.0`。
