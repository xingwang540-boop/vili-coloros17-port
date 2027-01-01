# TASKS.md — 可並行修復任務拆分（Xiaomi 11T Pro `vili` ColorOS 17 Port）

> 依據 `diag/bug_report.md`（2027-01-02 只讀體檢）拆分。
> 並行規則：每個任務**只可修改自己的專屬檔案**；下列共用整合檔案由整合者統一處理，**任何任務不得修改**：
> `tools/build_rom.sh`、`tools/verify_rom_offline.py`、`HANDOFF.md`、`AGENTS.md`、`.github/workflows/*`、`diag/*`。
> 若任務需要接入建置流程，請在任務回報中列明需求，由整合者統一修改。
> 狀態欄預設 `[TODO]`（可選：`[DOING]` / `[DONE]` / `[BLOCKED]`）。

---

## TASK-1 — [HARD] VoLTE／IMS HIDL 相容（BUG-03）

- **任務目標與對應 Bug**：對應 **BUG-03**（VoLTE／IMS 未註冊，`registerMmTelCapabilityCallback: registration failed, no ImsService available. Exception: code: 1`）。讓 ColorOS IMS 服務在 vili 的 HIDL `IImsRadio@1.0..1.7` 上完成註冊，消除 `no ImsService available` 並驗證 VoLTE 通話能力；須遵守 `ims.apk` 的 `sharedUserId="android.uid.qtiphone"` 簽名約束。
- **允許修改的專屬檔案／目錄**：
  - `tools/patch_ims_hidl_compat.py`（新增）
  - `tools/ims_compat/`（新增目錄，放離線分析筆記／測試腳本）
  - 禁止修改任何其他既有檔案（尤其 `tools/build_rom.sh`、`tools/verify_rom_offline.py`、`tools/download_donor.py`）。
- **驗收方式**：
  1. `python -m py_compile tools/patch_ims_hidl_compat.py`。
  2. 對抽取的 `ims.apk`（或 `oplus-telephony-common.jar` 相關 JAR）暫存副本執行 `--check`／套用，確認 ZIP 完整性、DEX 4-byte 對齊、SHA-1/Adler32 重算正確，且重複套用冪等。
  3. 實機刷入後 logcat `registerMmTelCapabilityCallback: registration failed, no ImsService available` 為 0，`dumpsys ims` 可見已註冊 ImsService，VoLTE 開關／通話可驗證。
- **建議難度**：`[HARD]`（涉及 Smali/DEX、HIDL↔AIDL 框架相容與簽名約束）
- **狀態**：`[TODO]`

---

## TASK-2 — [HARD] 音效 effect／SoundTrigger 修復（BUG-05）

- **任務目標與對應 Bug**：對應 **BUG-05**（`AudioFlinger: createEffect() error -2 from getEffectDescriptor` 620 次、`soundtrigger: audio_extn_sound_trigger_set_parameters: str_params NULL`）。找出缺失／不相容的 effect UUID 或 SoundTrigger HAL 模組，讓 effect 與 SoundTrigger 正常枚舉，消除高頻 `createEffect() error -2` 並通過熱詞／錄放音／硬解回歸。
- **允許修改的專屬檔案／目錄**：
  - `tools/patch_services_soundtrigger.py`
  - `tools/patch_audio_effects.py`（新增）
  - `tools/audio_effects/`（新增目錄，放音效配置／分析筆記）
  - 禁止修改任何其他既有檔案（尤其 `tools/build_rom.sh`、`tools/verify_rom_offline.py`、`sepolicy/*`）。
- **驗收方式**：
  1. `python -m py_compile tools/patch_services_soundtrigger.py tools/patch_audio_effects.py`。
  2. 對 `services.jar` 暫存副本執行 `python tools/patch_services_soundtrigger.py --check <services.jar>`，並確認修改後的 `.jar`/ELF 對應 `oat/*`（`.odex/.vdex/.art`）與 `.fsv_meta` 清除需求已列明。
  3. 實機 logcat `createEffect() error -2` 計數為 0、`Modules have not yet been enumerated` 不出現、SoundTrigger／音效功能實測正常。
- **建議難度**：`[HARD]`（涉及 DEX bytecode／SoundTrigger HAL 與音訊配置）
- **狀態**：`[TODO]`

---

## TASK-3 — [MID] SELinux AVC 殘餘清理（BUG-08）

- **任務目標與對應 Bug**：對應 **BUG-08**。以精準 `allow`／`dontaudit` 處理本輪聚合的 AVC：`system_server → priv_app` `setsched`、`mmlistservice → mediaprovider_app` `search`、`radio → priv_app` `search`、`platform_app → IDisplayPanelFeature` hwservice、`untrusted_app → ICryptoeng/default`、`priv_app_36 → IPerf` hwservice、`nandswap` capability；**嚴守紅線**：絕不授予 `radio` 存取 `vendor_hal_factory_aidlservice` 或 `default_android_service`。
- **允許修改的專屬檔案／目錄**：
  - `sepolicy/vili_sepolicy.cil`
  - `sepolicy/vili_product_file_contexts`
  - 禁止修改任何其他檔案（尤其 `tools/build_rom.sh`、`tools/verify_rom_offline.py`、`init/*`）。
- **驗收方式**：
  1. `python tools/filter_cil_rules.py sepolicy/vili_sepolicy.cil /tmp/vili_filtered.cil <CIL_REFS...>` 過濾成功。
  2. 於 CI 或本地以 `secilc -c 31/32/33` 全數編譯 PASS、`python tools/propctx_check.py` PASS。
  3. 檢查 diff 無任何 `radio` → `vendor_hal_factory_aidlservice`／`default_android_service` 規則；實機重開後目標 AVC 類型歸零且無新增核心 HAL 拒絕。
- **建議難度**：`[MID]`（明確的 SELinux CIL 規則調整與驗證流程）
- **狀態**：`[TODO]`

---

## 未列入並行任務（說明）

- **BUG-01（5G 訊號格）**：Fix 5 `e4d2d9f` 已提交並完成 CI 建置（`dev-test-v1` `source_rev=e4d2d9f`），待刷機實測，無需再拆修補任務。
- **BUG-02（Perfetto `traced`）**：Fix 6 `b1fc7c4` 已提交（`tools/build_rom.sh`／`tools/verify_rom_offline.py`），待下次增量建置與實機回歸。
- **BUG-04（Oplus 充電擴充）**：需先在低電量實測實際快充，再決定是否為 `getIChargerService` 加入相容 stub；且預期需修改共用檔案，暫不與其他任務並行。
- **BUG-06（AOD）／BUG-07（自動亮度）**：需實機熄屏／原廠固件對照驗證；BUG-07 已判定硬體／固件層，非 port 修補範圍。
- **BUG-09（`DmtpClient` 日誌刷屏）／BUG-10（選用 `dlopen` 失敗）**：P2 低優先，僅在確認影響功能時再開任務。
