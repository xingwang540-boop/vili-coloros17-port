# Fix 8 尚未解決項目研究與驗收計畫

2027-01-02 HKT ｜ Xiaomi 11T Pro vili ｜ Repo `040c0bc` ｜ 實機 `c543703f` 仍為 Fix 6 ｜ 研究用映像 Fix 7 `7bb6bfc`

本輪只讀查機、讀取 APK/DEX 與映像、離線模擬補裝工具，未安裝、改設定、重啟、刷機或修改 ROM 程式碼。NFC 及閃光燈已拆除，排除直接缺件報錯。以下引用的公開原始碼是相容性參考，ColorOS 17 的判斷以本機證據為先。Fix 8 的預期效果均待該版本上機。

## 決策摘要

| 順序 | 項目 | 目前能確定的事 | 下一個能作出判斷的檢查 |
|---|---|---|---|
| 1 | P1 IMS／VoLTE | 槽 0 註冊旗標為真，語音能力為假。donor IMS 工廠無 HIDL 路徑 | 核實通話承載與註冊事件來源，離線篩選同簽名 HIDL 候選 |
| 2 | P1 補裝判斷 | 兩個錯誤套件名已離線重現，會影響刷後驗收 | 直接以目標映像 Manifest 產生對照表，先測工具 |
| 3 | P1 電池資訊 | Fix 8 阻止 Oplus HAL 連線，健康度讀取仍會失敗 | 驗證系統端有無可信 SOH，沒有時只標示容量估算 |
| 4 | P1 通訊錄、音效 | 已有具體修補，未在 Fix 8 測過 | 分別驗收冷啟深色模式、AudioX 及普通音訊 |
| 5 | 功能缺口 SoundTrigger | 底包有部分語音模型庫和 XML，缺主要 HAL 實作 | 先做 32 位依賴與合法熱詞模型盤點 |
| 6 | P2 商店 AVC | 已定位 CE 與 DE 標籤不同，未對每條 AVC 做 inode 歸因 | 確認來源 UID、路徑、操作，再評估單一套件重標 |
| 7 | 待實測 | 光感已有事件，主鏡有 4K 輸出，AOD 已有設定 | 做實際亮屏、息屏、錄影、通話及睡眠回歸 |

## 1. IMS／VoLTE（BUG-03）

### 實機與反組譯證據

- `cmd phone ims get-ims-service -s 0 -d` 及槽 1 都回覆 `org.codeaurora.ims`。服務已啟動，位於 `com.qti.phone`。槽 0 的 `carrier_volte_available_bool=true`，槽 1 為 false。營運商開關不證明網絡已開通。
- `TelephonyDebugService` 依 `mPhoneId` 分段。槽 0 有 `mImsRegistered=true`、`mImsRegistrationOnOff=true`，但 `mMmTelCapabilities` 顯示 Voice、Video、UT、SMS 均為 false。槽 1 註冊為 false。另見 `RadioImsProxy[mHalVersion=-1.-1]`。需要確認各欄的產生者、時間與傳輸類型，不能把註冊旗標當作 VoLTE 成功，也不能將此描述為所有 IMS 均未註冊。
- `lshal -i` 與 vendor VINTF 均有 `vendor.qti.hardware.radio.ims@1.7::IImsRadio/imsradio0` 和 `imsradio1`。槽 0 的 `service check vendor.qti.hardware.radio.ims.IImsRadio/imsradio0` 回報 `not found`，vendor VINTF 未見對應 AIDL 宣告。查詢當時未見同名 Binder 服務，靜態宣告與執行中狀態須分開看。
- 實機 `/system_ext/priv-app/ims/ims.apk` 內 `org.codeaurora.ims.ImsRadioHalFactory.newImsRadioHal`（114 bytes，偏移用 16-bit DEX code unit）在 +23 查 `isAidlHalAvailable`，+29 查 `ImsRadioAidl.isAidlAvailable`，+40 建立 AIDL，+51 建立 `ImsRadioNotSupportedHal`。後者的 `isAlive()` 及 `isFeatureSupported()` 固定 false，`queryServiceStatus()` 及 `getImsRegistrationState()` 轉入 `fail()` 拋例外。另核實 `isAidlAvailable` 拼接 QTI AIDL 服務名並呼叫 `ServiceManager.isDeclared`。該工廠沒有建立 HIDL 客戶端的分支。這是具體相容性缺口，仍須追蹤執行時實際選擇與營運商因素。
- Android 的 `android.hardware.radio.ims.IRadioIms`、Qualcomm 的 `vendor.qti.hardware.radio.ims.IImsRadio` 以及 Android 的 `ImsService` 是三個不同介面。原先 `RILJ ... updateAllowedImsServices ...` 單行無法定位 QTI 應用層失效。參考 [AOSP IMS 架構](https://source.android.com/docs/core/connect/ims)、[RIL 介面選擇](https://android.googlesource.com/platform/frameworks/opt/telephony/+/refs/heads/main/src/java/com/android/internal/telephony/RIL.java#948)、[MmTel 語音能力](https://developer.android.com/reference/android/telephony/ims/feature/MmTelFeature.MmTelCapabilities)。

### 優先解法與停止條件

1. 先在正常覆蓋下對同一槽取待機、通話中、掛線後三個時間點。保留 MMTEL Voice、註冊接入技術、ImsPhoneCallTracker 的通話狀態、語音 RAT 及 CSFB 變化。只記狀態，不記電話號碼。若能接通實際 IMS 語音，先追查狀態回報差異，暫緩換包。普通通話測試須由用戶安排，不撥緊急號碼。
2. 從可合法使用的 ColorOS 同系 ROM 離線篩選，15/16 只屬候選。先核對簽名沿革、shared UID、Manifest 服務、實際 HIDL factory 分支和介面版本、依賴 JAR/JNI、SDK 與特權權限，再使用匹配 boot classpath 做 ART 驗證。編譯驗證僅能排除部分載入問題。本次未取得已驗證可替換的 APK。
3. UID 10150 由 `org.codeaurora.ims`、`com.qualcomm.qcrilmsgtunnel`、`com.qualcomm.qti.telephonyservice` 共用。不同簽名、缺依賴或僅有 AIDL 的包淘汰。禁止偽造能力、混刷 modem、改 NV、關閉簽名檢查或放寬 radio 權限。參考 [共享 UID 規則](https://developer.android.com/guide/topics/manifest/manifest-element#uid)。
4. 通過條件為對應 SIM 的 Voice 可用、實際來電與去電走 IMS、有雙向聲音、切換與掛斷後數據正常，沒有新 radio 或 CNE 崩潰。若只能 CSFB，保留為降級。

## 2. Enco X3 與補裝工具（SYS-01）

直接讀取已校驗 Fix 7 `super.img` 的 sparse／EROFS 內容，解壓 APK 中的二進位 Manifest。Fix 8 建置完成後要對最終映像再比對一次。Fix 7 的以下主 Manifest 有完整版本及套件名，避免誤取應用內嵌 SDK 的其他 Manifest。

| 目錄 | 實際 package | Fix 8 工具提示 |
|---|---|---|
| Melody 17.5.1 | `com.oplus.melody` | **錯**，第 31 行寫 `com.heytap.headset` |
| Health | `com.heytap.health` | 相符 |
| BackupAndRestore | `com.coloros.backuprestore` | 相符 |
| OcrScanner | `com.coloros.ocrscanner` | 相符 |
| OplusDocumentsReader 17.1.28 | `andes.oplus.documentsreader` | **錯**，第 35 行寫 `com.oplus.documentsreader` |
| OppoTranslation | `com.coloros.translate` | 相符 |
| Shortcuts | `com.coloros.shortcuts` | 相符 |

- `tools/install_delapps_dirty.py:123,141,154–164` 的只讀檢查及第一次跳過安裝以提示名為準。模擬 user 0 已有全部七包，實際兩項返回 `not-installed-or-unknown`。本機 PATH 無 aapt2，解析失敗回退提示的路徑可能反覆安裝或跳過錯誤套件。未在手機執行安裝。
- 建議先修對照表，CI 再從每個主 APK 生成或核對清單。檢查與安裝共用同一解析結果。未知包名應停止該項並報告，成功後重新查 user 0。測試全有、全無、另一個耳機 App 已裝、無 aapt2、重跑兩次。第二次不得重裝。
- Melody 主 Manifest 確有 `com.oplus.melody.providers.MelodyProvider` 和 `com.oplus.melody.provider.EarphoneControlProvider`，分別受 `oplus.permission.OPLUS_COMPONENT_SAFE` 與 `com.oplus.permission.safe.IOT` 保護。Fix 6 SystemUI 查到兩個授權均為 true。這支持先驗證安裝與 Provider 解析。仍須確認 Melody 自身所需權限、藍牙配對及後台狀態。
- 刷後先查這兩個 authority 的實際解析，經授權才補裝缺少的 App。再測開盒、連接、左右耳與盒電量、降噪切換、重連，另驗證 UserCenter、RomUpdate 和 CardService。不得以單純 APK 存在或日誌消失結案。

## 3. 電池健康與充電（BUG-04）

**藉由系統現有 Health HAL 做唯讀顯示，先保留不可用狀態。** 本次滿電取樣如下。

| 來源 | 值 | 可作的判斷 |
|---|---|---|
| `android.hardware.health.IHealth/default` | `batteryFullChargeUah=3048000`，`batteryFullChargeDesignCapacityUah=5000000` | 本次容量比 60.96% |
| 同一 HAL | `batteryStateOfHealth=0`，`batteryCycleCount=582` | 與可用容量不符，不能直接顯示為健康度 0% |
| `/sys/class/power_supply/battery` | `status=Full`、`capacity=100`、`charge_counter=charge_full=3048000` | 此刻兩數相等，須在不同電量再測。不能用當前剩餘電量做分子 |

- `tools/patch_oplus_services.py:129–149` 使 `ensureConnect()Z` 固定 false。Fix 6 的 `OplusBatteryServiceFeature.getUIsohValue()I` 在 false 分支記錄 `failed to get ICharger service` 並回傳 -1。這項變更防止該路徑再次連線，健康頁沒有得到新數據源。另有 `BatteryMessageHelper.getBatterySoh()` 自行連線，應分開計數。
- 在該類 DEX 找到 50 個方法含直接呼叫 `ensureConnect` 的指令模式，包括 `getFastCharge`、`getPsyBatteryFcc`、`getWiredOtgOnline`、`getSmartChgMode`。這是影響範圍，未證明出現 50 項新故障。舊機本已缺 ICharger。刷後要比較 `getIChargerService fail` 和 `failed to get ICharger service` 兩種訊息，並檢查充電、OTG、溫控及耗電。
- 建議在支援該功能的框架服務取得 HealthInfo 快照，保留原有 caller 權限。驗證平台 SOH 是否可信，否則先在滿電、放電中、再次充滿比較 `charge_full` 是否穩定。若與即時 `charge_counter` 同步下跌，放棄該估算。可信時才以「估算可用容量」另列數值及週期，不能把估算寫回系統健康讀數或偽造驗證結果。若原生 UI 無法區分含義，優先保留「未提供」。目前未證明電池真實健康度只有 61%。
- 參考 [Linux power_supply](https://docs.kernel.org/power/power_supply_class.html)、[Android HealthInfo](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/health/aidl/android/hardware/health/HealthInfo.aidl)、[BatteryHealthData](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/health/aidl/android/hardware/health/BatteryHealthData.aidl#39)。這些欄位不代表原廠電池身分認證。

## 4. SoundTrigger 離線熱詞（BUG-05a）

**可進行相容性驗證。** 保留現有限制失敗重試的 `tools/patch_services_soundtrigger.py` 作回退。語音輸入和離線低功耗熱詞應分開驗收。

| 層級 | 本機證據 |
|---|---|
| 服務 | `/vendor/bin/hw/android.hardware.audio.service` 有 Soundtrigger 2.0 至 2.3 的介面字串。實際 maps 載入 `/vendor/lib/hw/android.hardware.audio@7.0-impl.so` 與 `audio.primary.lahaina.so`，即 32 位路徑 |
| 回調 | 32 位 audio.primary 內有 `sound_trigger.primary.%s.so`、`audio_hw_call_back` 及 `sound_trigger_hw_call_back` 字串。仍須以 ELF 動態符號表核實導出及 ABI |
| 配套 | `ro.vendor.audio.soundtrigger=sva`，`/vendor/etc/audio/sku_lahaina/` 有 mixer paths 與 platform info，亦有 `/vendor/lib/liblistensoundmodel2.so`、`libcapiv2svacnn.so`、`libcapiv2svarnn.so` |
| 缺口 | 未找到兩個實作模組、對應 VINTF 宣告或已註冊的 `ISoundTriggerHw`。框架層服務有列出。單憑 `Modules have not yet been enumerated` 不足以判斷缺件 |

[vili 裝置樹](https://github.com/aosp-vili/android_device_xiaomi_vili/blob/lineage-23.2/proprietary-files.txt#L79-L80) 列出同名 XML。[SM8350 共用設定](https://github.com/aosp-vili/android_device_xiaomi_sm8350-common/blob/lineage-23.2/common.mk#L37-L47) 列出 `sound_trigger.primary.lahaina` 和 `android.hardware.soundtrigger@2.3-impl`。[BoardConfig](https://github.com/aosp-vili/android_device_xiaomi_sm8350-common/blob/lineage-23.2/BoardConfigCommon.mk#L45-L47) 啟用開源 STHAL。[LineageOS ST HAL 建置檔](https://github.com/LineageOS/android_vendor_qcom_opensource_audio-hal_st-hal/blob/lineage-23.2/Android.bp) 可用來盤點依賴。參考樹使用 Audio 6.0，本機為 7.0，不能直接套整組預編譯庫。

1. 先取得匹配 Infinity-X 底包的分支與編譯設定。比對 32 位動態庫依賴、callback ABI、linker namespace、模型 UUID、DSP 韌體及助理是否能提供相容的合法模型。缺模型時即使服務成功註冊也不能宣稱熱詞可用。
2. 資料齊備後才在離線 vendor 副本驗證兩個模組與 VINTF 相容性，核對標籤與 capability，禁止只加宣告。若需要更新 vendor，增量建置要明確包含 vendor。先做隔離測試，避免連帶影響共用音訊服務。
3. 驗收依次看服務枚舉、載入與卸載測試模型、實際喚醒、通話和錄音搶佔、熄屏待機耗電及 audio HAL 死亡次數。缺任一關鍵條件時保留安全降級。參考 [AOSP Sound Trigger](https://source.android.com/docs/core/audio/sound-trigger)。

## 5. 通訊錄、AudioX、商店權限

### 通訊錄

Fix 6 崩潰紀錄為 01-02 14:35:28 `com.android.contacts` 的 `preInflate` 執行緒發生 `StackOverflowError`，重複出現 `NightModeUtils.kt`。實機 `DarkMode_BackgroundMaxL_System=null`。Fix 8 的 `init/zz_vili_port.rc:45–50` 在 boot_completed 後啟動 `init/vili_boot_defaults.sh`，只為空值填入 8.0。

應驗證腳本能否以實際 shell 身分寫入、已設值是否保留、首開時序及多用戶。null 與崩潰同時存在尚不足以證明唯一根因。一般與深色模式各連續開啟 10 次，含撥號、聯絡人詳情、返回及背景預載，核對 crash 記錄。若已為 8.0 仍然遞迴，追查取值及回退分支，勿重複覆蓋用戶設定。

### AudioX

- Fix 6 最近 3,000 行 main/system 抽樣命中 13 次 `41f6c0f4-5d8f-11ec-bf63-0242ac130002`。程序 `com.oplus.persist.multimedia` 同時載入 AudioEffectCenter 與 Atlas。實際在 `AudioEffectCenter.apk` 的 `Lc0/a;.<clinit>` 找到 UUID，建構子呼叫 AudioEffect。
- `ro.oplus.audio.effect.type=audiox_merge`。在 `Lf0/b;.c/d/e` 找到通用開關、combined 與 audiox 三個判斷，對應 `tools/build_rom.sh:587–590`。合併模式判斷依賴通用與 combined。若 Fix 8 影響正常音效，優先在副本測試只關閉兩個特定功能，保留通用開關，再比較同一播放負載。參考 [AudioEffect.queryEffects](https://developer.android.com/reference/android/media/audiofx/AudioEffect#queryEffects())。
- 驗收目標為該 UUID 不再無效建立，普通揚聲器、藍牙、通話、錄音及可用效果不退化。此方案屬於停用無硬件配套的功能，沒有恢復專有 AudioX 引擎。

### 商店 AVC

`com.heytap.market` 是 targetSdk 36 的 priv-app。實機 seapp 規則為 `priv_app_36` 配 `privapp_data_file`。查到 `/data/user/0/com.heytap.market` 為 `privapp_data_file`，但 `/data/user_de/0/com.heytap.market` 及 11 個第一層項目為 `app_data_file`。此差異已確認，本輪未逐一匹配舊 AVC 的 inode。

先在正常使用商店時比對來源 UID、目標類別、操作及 inode，經授權後才評估 PackageManager／installd 的單一包 DE 資料重標。保留登入及下載狀態，不清資料、不全域重標、不加廣泛 allow。參考 [AOSP seapp_contexts](https://android.googlesource.com/platform/system/sepolicy/+/refs/heads/main/private/seapp_contexts)、[installd 的套件資料處理](https://android.googlesource.com/platform/frameworks/native/+/android16-qpr2-release/cmds/installd/InstalldNativeService.cpp)。

## 6. 功能回歸與可量度的通過條件

| 項目 | 本輪判斷 | 驗證方法 |
|---|---|---|
| 自動亮度 | Fix 6 有 tcs3701 及 42 筆事件。取樣時螢幕 OFF，不能由關屏時 `mAutoBrightnessEnabled=false` 判定故障 | 亮屏、確認自動模式、固定頁面與同一滑桿位置。暗至亮再至暗做三輪，等防抖後記錄感應器事件時間、lux、目標亮度與實際背光。若無新事件先查感應器，若有事件無目標改變查策略，目標改變但面板不變再查背光 |
| AOD | Doze 設定 0.062992126 已存在，未證實畫面正常 | 暗房及一般室內光各做五輪鎖屏、AOD、側指紋喚醒。記錄 DOZE 期間實際面板亮度、黑屏、閃爍及解鎖延誤 |
| 後置 4K | `media.settings.xml=/vendor/etc/media_profiles_vendor.xml`，2160p 為 H.264 50 Mbps 30 fps。Camera 0 有 3840×2160 輸出 34/35/33，Camera 1 未見。不能只看另一個缺少 4K 的 V1_0 檔案 | 主鏡錄製 60 秒，核對成品尺寸、幀率、音軌與同步。選項缺失時先查 Aperture/CameraX 篩選；啟動失敗再查 session、encoder 配置。前鏡不列必過項 |
| 4K 解碼與 HDR | `debug.stagefright.ccodec=4` 已生效。註冊資訊無法確認播放器的實際選擇 | 用自有 HEVC Main10、VP9 4K 測試片，查播放期間實際 codec、掉幀、HDR 輸出和音畫同步，分開記錄硬解和顯示結果 |
| 快充、深睡 | USB 測試環境不能代表大功率充電與待機 | 用相容充電器、線材及功率表記錄起始電量、溫度與輸入功率，不調整保護設定。拔線 6–8 小時比較相同訊號條件下待機耗電及喚醒 |
| 穩定性 | Fix 6 的 CNE、traced 已有長時間運行證據，尚無 Fix 8 實機樣本 | Fix 8 經確認刷入後，比對 15 分鐘和 24 小時的 PID、crash、ANR、新 tombstone、DmtpClient AVC，另做 Wi-Fi／行動數據切換及側指紋回歸 |

參考 [自動亮度控制器](https://android.googlesource.com/platform/frameworks/base/+/master/services/core/java/com/android/server/display/AutomaticBrightnessController.java)、[Camera2 輸出與幀時](https://developer.android.com/reference/android/hardware/camera2/params/StreamConfigurationMap)、[CamcorderProfile](https://developer.android.com/reference/android/media/CamcorderProfile#QUALITY_2160P)。

## 7. 下次接手的查核順序

1. 核對最終映像的來源、目標分區、離線驗證結果及 APK Manifest。不要單憑建置成功把實機問題結案。
2. 先在電腦上處理補裝工具的套件名和離線測試。這項變更獨立於 ROM，不必為此重建 super。
3. 用戶同意上機後先採集原始狀態。不要在建立基線前補裝、改權限或清除任何資料。按上文分模組驗收，所有 logcat、dmesg、dumpsys、建置日誌均先過濾關鍵錯誤、去重、限量。
4. IMS 和 SoundTrigger 各開獨立實驗，確保變更可以單獨回退。商店資料重標需另行授權。不得為完成清單而改動已移除硬件、簽名、基帶、充電保護或 SELinux 紅線。
