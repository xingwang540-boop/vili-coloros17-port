# HANDOFF.md — Xiaomi 11T Pro (`vili`) ColorOS 17 Port

> 最後更新：2027-01-01（`HEAD` 基於 Fix 3 `3a72dce`，CI Run `53121231707`，實機已刷入 `dev-test-v1`）

## 1. 當前進度與實機狀態

- **實機版本**：`vili`（`c543703f`）已透過 `fastboot flash super` 保留資料髒刷 Fix 3（`3a72dce`）並成功開機。
- **已實機驗證通過**：
  - 螢幕比例、73px 物理圓角、84px 置中挖孔、102px 狀態列置中對齊（Fix 1 `3bb9340` + Fix 2 `5234446`）。
  - 全部系統 App 正常開啟、解決「設定 → 關於本機」ANR 與 `loc_sys_service` 崩潰循環（Fix 1 + Fix 2）。
  - **Issue C — 側邊指紋錄入與解鎖**：正常可用（Fix 3：`getEnrollmentTotalTimes` 回傳 `-1` 自動校準小米 `fpc1541` 總步數）。
  - **Issue F — OPPO 應用商店（`com.heytap.market`）直接安裝 App**：正常可用（Fix 3：恢復 `/my_stock/priv-app/KeKeMarket` 特權系統應用）。
- **當前連接狀態**：實機已開機於桌面，但電腦端暫未見到 USB ADB（疑似 ColorOS 重啟後切回「僅充電」），尚未拉取 Fix 3 開機後 log。**請先保持開機勿重啟**，以便保留本次 8MB 開機早期 logcat。

## 2. 最近關鍵提交與改動檔案

- `3a72dce`（Fix 3）：`tools/patch_oplus_services.py`、`tools/patch_oplus_telephony.py`、`tools/build_rom.sh`、`init/zz_vili_port.rc`、`tools/verify_rom_offline.py`。
- `5234446`（Fix 2）：新增 `tools/patch_oplus_perf_waits.py`、`tools/patch_oplus_telephony.py`，更新 `ViliFrameworkOverlay`、`vili_sepolicy.cil`、`zz_vili_port.rc`、`build_rom.sh`。
- `3bb9340`（Fix 1）：建立 `/mnt/vendor/my_*` 軟連結、恢復 OnePlus 品牌門檻、新增 `ViliOplusFrameworkOverlay` 關閉軟體圓角遮罩。

## 3. 剩餘最後 2 個 Bug 與已確認證據

### Issue D — 5G 訊號格仍顯示 4 格空心灰格（`都係唔得`）
- **已做**：Fix 2 修補 `OplusSignalStrengthStandard.getSignalStrengthLevel`（NOP `JP_SIGNAL_STRENGTH` 分支）；Fix 3 追加修補 `OplusServiceStateTrackerImpl.onSignalStrengthResultExt`（byte `0xA0` `38001100 -> 28110000` 繞過 `OplusSignalSmooth`）。
- **待查**：實機仍為空心格，需連上 ADB 過濾檢查：
  - `dumpsys telephony.registry` 與 `dumpsys phone` 中的 `SignalStrength`（`mOEMLevel_0/1`、`getLevel()`、`CellSignalStrengthNr/Lte`）。
  - `dumpsys activity service com.android.systemui/.SystemUIService` 中的 `MobileConnectionLog` / `primaryLevel` / `SignalCallback`，確認是否另有 `OplusServiceStateTracker`／`SystemUI` 層覆寫或 `/data/dalvik-cache` 舊快取。

### Issue E — 自動亮度失效（`mLightSensor = null`，`android.sensor.light(5)` 缺失）
- **已排除**：kernel `.config`（僅差 5 個 `CONFIG_KSU_*`）、`dtbo.img`、`vendor_boot.img` DTB、`/vendor/etc/sensors/*`、`sensors.ssc.so`、`xiaomi-multihal`、`sscrpcd`、`sensors.qti`、`citsensor-impl.so`、`vendor/build.prop` 均與 Infinity-X 一致；其他 47 個 SLPI 感應器（`lsm6dso`/`ak0991x`/`bmp285`/`sx932x`/`sx933x`）皆正常出數據。ColorOS `SensorDelegate` 已反編譯確認一旦出現 `TYPE_LIGHT(5)` 會自動接管。
- **盲點已解除（待拉 Log）**：前兩版因 `logd` 預設 256KB 環形緩衝過小，`sscrpcd`（早期 PID）／`xiaomi-multihal`／`sensors.ssc.so` 及 `audit(0.0:1..101)` 全被覆蓋。Fix 3 已在 `product/etc/build.prop` 設定 `ro.logd.size=8M`（`main=8M`、`system=4M`、`crash=4M`、`events=2M`）與 `persist.logd.audit.rate=0`。

## 4. 下一步行動

1. **恢復 ADB 連線（勿重啟）**：用戶拔插 USB 切「傳輸檔案」確認 USB 調試授權（或提供無線調試 `IP:Port`）。
2. **過濾抓取 Fix 3 診斷證據**（依 `AGENTS.md` 規則先落地再過濾，禁止整份 log 讀入上下文）：
   - 針對 **Issue E**：從 8MB `logcat -b all -d` 過濾 `sscrpcd|sensors\.ssc|sensor_factory|xiaomi-multihal|tcs37|bu270|ambient_light|citsensor|slpi|avc:  denied`（特別檢查最早 `audit(0.0:` 條目）並核對 `dumpsys sensorservice` / `dumpsys display`。
   - 針對 **Issue D**：過濾 `dumpsys telephony.registry`、`dumpsys phone`、`dumpsys activity service com.android.systemui/.SystemUIService` 中的訊號強度與 `primaryLevel`，確認 `oplus-telephony-common.jar` 已生效並定位真正清零訊號格的呼叫點。
3. **打包 Fix 4（Option B 增量 CI）**：針對確認根因修補 Issue D 與 Issue E，本地跑 `py_compile` + `--check` + LF 檢查後，只重建受影響分區（`mode=incremental`），下載校驗後提示用戶手動入 FASTBOOT 髒刷 `super.img` 實機驗證。
4. **收尾發布 `v1.0.0`（僅於全數實機 PASS 後執行）**：刷新 `built-baseline-v1`、以 `publish_release=true` 發布正式 `v1.0.0`、移除 `README.md` 的 WIP 警告、同步本地 `ROM_成品_一鍵刷機包` 並清理 `dev-test-v1`／`diag-vili.yml`。
