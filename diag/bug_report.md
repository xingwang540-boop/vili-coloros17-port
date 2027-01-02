# vili ColorOS 17 移植審計報告

**2027-01-02 01:32–01:42 HKT（UTC+8）** · 靜態基準 `60cbf1c` 及當時工作樹 · 實機 `2107113SG` / `PJZ110_17.0.0.103(CN01)`

本次有 **1 個實機 P0**（同一服務崩潰兩次）及 **1 個刷機流程 P0**（錯誤參數可清除資料）。手機能開機，未觀察到 `system_server` 崩潰。刷機流程只測判斷式，沒有清除資料。先處理 CNE 回調狀態及刷機模式，再處理建置安全和 P1 功能。

**讀法**　[編號] 問題簡述｜證據（位置或最多三行原始摘錄）｜根因分析｜一句修復方向。實機與離線測試分列。P2 記錄已確認的檢查缺口或拒絕事件，未證實的功能影響另列。編號沿用舊報告供 `TASKS.md` 對照。

## P0（致命／核心程序崩潰／資料損失）

- **[BUG-11] 實機 Qualcomm 網絡服務 `.qtidataservices` 兩次崩潰**｜`01-02 01:33:30.145 21914 22017 E QCNEJ/DataCallAgent: Unable to request network`<br>`01-02 01:35:24.910  1649  6054 I am_crash: [21914,0,.qtidataservices,545799757,java.lang.IllegalArgumentException,NetworkCallback was not registered,ConnectivityManager.java,5586,0]`<br>`at com.qualcomm.qti.cne.datacall.DataCallAgent$Tracker.destroyNetworkRequest(DataCallAgent.java:410)`｜請求失敗後，停止流程仍取消未註冊的回調。實機 `/vendor/app/CneApp/CneApp.apk` 的 `classes.dex` 在 `0xd970` 直接呼叫 unregister，`tearDownDataCall(DataCallAgent.java:274)` 對該呼叫只捕捉 `NullPointerException`，未接住 `IllegalArgumentException`。｜先追查請求被拒的權限，讓 Tracker 只在註冊成功後清理一次，回歸請求失敗及重複停止。
- **[FLASH-01] Linux/macOS 缺參數或誤拼會進入清資料分支**｜`flash_template/Flash_Linux_macOS.sh:6,21-32`，只取第 6、28 行做 Bash 判斷測試，無參數、`Keep`、`--keep` 均為清除，僅 `keep` 保留。｜預設是 `clean`，任何不等於小寫 `keep` 的值都會在前序刷寫成功後清除 userdata 和 metadata，沒有再確認。｜在連接裝置前嚴格驗證模式，缺漏或未知值退出，只有明確選擇並確認清除才可執行。

**BUG-11 交叉核對**　DropBox 的兩份 `system_app_crash` 與 AndroidRuntime PID 3443、21914 分別對應 01:33:24、01:35:24，後續 PID 23170 已運行。兩次相隔約 120 秒，截至 01:42 未見第三次。共用程序亦載有 `vendor.qti.iwlan` 和 `vendor.qti.hardware.cacert.server`。未證實全機斷網或其他程序連帶崩潰。兩個 `createNetworkRequest` 多載在 `0xd858` 和 `0xd8dc` 都捕捉 `SecurityException` 並記錄上述請求失敗，未記錄具體被拒權限。APK SHA-256 為 `52cb48a5053b48c51868b5832e8252b892a35e5b0af85d4f874ed5d392b83e57`。倉庫目前只有 vendor 複製及 HAL 補丁入口（`tools/build_rom.sh:156,352-354`），未找到 CNE 專用補丁。

## P1（功能失效／降級／邏輯錯誤）

### 實機

- **[BUG-02] Perfetto traced 約每 5 秒重啟**｜`host_impl.cc:163 Failed to create vsock://-1:2010 (errno: 97, Address family not supported by protocol)`<br>`[  483.738886] init: Service 'traced' (pid 22861) exited with status 1`<br>`[  488.754408] init: Service 'traced' (pid 22882) exited with status 1`｜實機 `/product/etc/build.prop:89` 仍設 vsock relay，內核配置為 `# CONFIG_VSOCKETS is not set`，多次取樣均為 `restarting`。｜沿用 Fix 6 `b1fc7c4` 的 `tools/build_rom.sh:598-601` 與 `tools/verify_rom_offline.py:260-268`，後續經授權上機再確認服務及查詢持續正常。
- **[BUG-03] IMS 能力與註冊回調失敗**｜`W/Telephony( 3436): registerMmTelCapabilityCallback: registration failed, no ImsService available. Exception: code: 1`<br>`registerImsRegistrationCallback: registration failed, no ImsService available. Exception: code: 1`｜框架在註冊時找不到可用的 ImsService，儘管 `vendor.imsdaemon`、`vendor.ims_rtp_daemon` 均 running。｜按 SIM 插槽比對框架選用的 IMS 套件、綁定權限及 HAL 介面，再驗證通話是否留在 LTE。
- **[BUG-04] Oplus 充電擴充持續取不到 ICharger**｜`D/OplusBatteryServiceFeature( 1649): getIChargerService fail`<br>`failed to get ICharger service`｜同一次緩衝區取樣有 3,335 筆第一種訊息，查詢未取得服務。AC 有供電且電量 100%，目前無快充速度證據。｜依硬體能力選用充電介面，缺少擴充時使用標準電池資訊並限制重試。
- **[BUG-05] AudioFlinger 無法建立部分音效**｜`W/AudioFlinger( 1044): createEffect() error -2 from getEffectDescriptor`｜同一窗口 187 筆描述符查找失敗，尚無對應 UUID。取樣音軌 `writeErrors=0`。｜逐一對照請求的 UUID 和 vendor 音效清單，只停用確實缺少的效果。
- **[BUG-05a] SoundTrigger 的指定 HAL 載入失敗**｜`audio_extn_sound_trigger_init: error dlopen failed: library "/vendor/lib/hw/sound_trigger.primary.lahaina.so" not found`<br>`E/soundtrigger( 1054): audio_extn_sound_trigger_set_parameters: str_params NULL`<br>`Modules have not yet been enumerated.`｜指定的庫路徑缺檔，查詢時 middleware 未完成枚舉，框架服務本身有註冊。三項觀察尚不足以證明熱詞功能完全不可用。｜核對底包提供的介面與位元架構，分別驗證模組枚舉及無模組時的參數處理。
- **[BUG-07] 自動亮度已啟用但缺少環境光輸入**｜`mAutoBrightnessEnabled=true`<br>`mLightSensor=null`<br>`mAmbientLux=-1.0`｜sensorservice 枚舉 49 個硬體感應器，沒有 `android.sensor.light`，距離感應器仍存在。光感缺失已確認，晶片或匯流排故障尚未確診。｜保留 Issue E 為獨立問題，先以既有同機底包資料比對感應器枚舉與 SLPI 探測結果。

### 建置、解包與 CI

- **[BUILD-01] 卸載失敗後仍遞迴刪除掛載目錄**｜`tools/build_rom.sh:51-55,703,712-717,741-744`｜建置以 root 綁定主機 /dev 及各分區，卸載失敗被忽略後立即遞迴刪除，下一次啟動該步亦先刪舊目錄。若掛載仍在，會遍歷來源內容。未執行刪除測試。｜使用每次建置獨立的掛載目錄，卸載失敗即中止，確認沒有子掛載才清理。
- **[BUILD-02] 增量建置可靜默漏掉指定分區**｜`.github/workflows/build-rom.yml:15-19,143`、`tools/build_rom.sh:19,31-33,91-101,747-755`、`tools/verify_rom_offline.py:82-84`｜實測 `system, product` 只讓 Bash 命中 system，Python 卻選中兩者。組裝 super 時 product 會沿用舊映像。空字串兩邊都選零個。｜入口先去空白、拒絕空清單及未知名稱，再把同一份規範化清單傳給建置、驗證和打包。
- **[OTA-01] 本機解包器把 MOVE 當成 ZERO**｜`tools/extract_local_payload.py:116-136`、[AOSP InstallOperation.Type 定義](https://android.googlesource.com/platform/system/update_engine/+/refs/heads/main/update_metadata.proto#153)｜規格中 MOVE 為 2，ZERO 為 6。記憶體測試的 6 拋出 `Unsupported InstallOperation type 6 in product`，2 卻寫出全零並顯示 PASS。｜依協定處理 ZERO，遇到需要來源映像的操作先檢查支援條件，無法處理時明確報錯。
- **[OTA-02] 分區內容與 manifest 雜湊不符仍顯示 PASS**｜`tools/extract_local_payload.py:107-113,138-156`｜預先設好檔案大小，最後只驗長度。獨立 REPLACE 測試寫入 4,096 個 X，manifest 宣告同長度 Y 的 SHA-256，仍顯示 PASS。｜驗證操作範圍、實際輸出長度及 manifest 提供的分區雜湊，失敗時拒絕交付。
- **[OTA-03] 先前校驗失敗的 donor 重試時可被當作成功**｜`tools/oplus-ota:165-170,401-415`、`tools/download_donor.py:64-80`｜下載後 MD5 不符會保留檔案並退出 2，下次遇到等長檔直接退出 0，呼叫端亦未按 pkg.md5 重驗。｜重用前核對預期摘要，下載到暫存檔並通過校驗後才換名。
- **[XML-01] 功能開關替換會破壞合法的成對 XML 標籤**｜`tools/build_rom.sh:516-532,534-551`｜記憶體測試用 `oplus.software.radio.nsa_signal_optim`，自閉標籤通過，成對標籤只替換開頭，留下孤立閉標籤而出現 `mismatched tag`。未發現此版本實機 XML 因此損壞。｜按 XML 元素移除整個節點並在原地寫回前重新解析。
- **[CI-01] 分區 artifact 的校驗清單綁死 runner 路徑**｜`.github/workflows/build-rom.yml:172-184,186-191`｜影像複製到 /tmp/inc_out，清單卻記錄 /work/out 下的絕對路徑，下載後直接核對會找錯位置。只影響不組裝 super 的分區產物。｜在產物目錄用相對檔名產生清單，換到另一目錄再做校驗測試。
- **[CI-02] 正式包分卷數浮動，Windows 合併器固定四卷**｜`.github/workflows/build-rom.yml:259-260`、`flash_template/0_Merge_and_Extract.bat:17-24,38-49`｜CI 每 1900 MiB 切卷，合併器僅讀 00 至 03，少一卷即中止，多出的卷會漏讀，亦未核對分卷清單。｜依 RELEASE_PARTS_SHA256.txt 驗證卷數、連續性和校驗值後依序合併。

## P2（潛在隱患／紅線檢查缺口／非致命報錯）

### 實機報錯及 SELinux

以下 AVC 按來源域、目標型別、物件類別及操作去重，排除診斷 shell。每條只摘錄必要欄位。logcat 與 dmesg 可能記錄同一事件，沒有把次數相加。**已確認拒絕，尚未證實硬體功能因此中斷。**

- **[BUG-08a] NFC 資料目錄寫入被拒**｜`avc:  denied  { write } for  comm="com.android.nfc" name="nfc" dev="dm-6" ino=386 scontext=u:r:nfc:s0 tcontext=u:object_r:vendor_nfc_vendor_data_file:s0 tclass=dir permissive=0`｜NFC 程序對 vendor 目錄缺寫入權，取樣仍為 on。｜比對目錄標籤、預期寫入者及實際讀卡操作，再決定是否需修正路徑。
- **[BUG-08b] 相機、音訊、Wi-Fi 屬性讀取被拒**｜`scontext=u:r:hal_camera_default:s0 tcontext=u:object_r:default_prop:s0 tclass=file permissive=0`<br>`scontext=u:r:audioserver:s0 tcontext=u:object_r:vendor_default_prop:s0 tclass=file permissive=0`<br>`scontext=u:r:system_server:s0 tcontext=u:object_r:wifi_hal_prop:s0 tclass=file permissive=0`｜三者均有 read 拒絕，Wi-Fi 來自 OplusWifiCPUThr，前兩者尚無具體屬性鍵名。｜先定位使用的鍵和呼叫端，不對預設屬性型別作整類放行。
- **[BUG-08c] 顯示、電源及充電擴充服務查詢被拒**｜`interface=vendor.oplus.hardware.displaypanelfeature::IDisplayPanelFeature sid=u:r:surfaceflinger:s0`<br>`name=vendor.qti.hardware.display.config.IDisplayConfig/default scontext=u:r:hal_power_default:s0`<br>`name=vendor.oplus.hardware.charger.ICharger/default scontext=u:r:horae:s0`｜三項皆為 find 拒絕。最後一項的來源域並非 BUG-04 記錄的 system_server，不能直接認定同一根因。｜先確認服務實際註冊及裝置支援情況，再逐項比對服務標籤。
- **[BUG-09] radio 查詢通訊中心被拒且 DmtpClient 重複綁定失敗**｜`D/DmtpClient( 3647): bindCommCenterDaemon ejava.util.NoSuchElementException`<br>`name=vendor.oplus.hardware.communicationcenter.IDmtpService/default scontext=u:r:radio:s0 tcontext=u:object_r:default_android_service:s0`<br>`interface=vendor.oplus.hardware.communicationcenter_compat::IDmtpService sid=u:r:radio:s0`｜AIDL 與 HIDL 查詢均見 find 拒絕，同一取樣窗口有 379 筆綁定錯誤，未建立和 CNE 崩潰的因果關係。｜不支援此擴充時停止高頻探測，遵守 `AGENTS.md:63` 的 radio 禁授規則。
- **[BUG-12] CNE 拒收熱點狀態值 0**｜`E QCNEJ/NativeHalConnector: Failed to parse input for notifyWifiApStateChanged:java.lang.IllegalArgumentException: WIFI_AP_STATE is out of bounds: 0`｜01:33:25 服務重建後，轉換器拒絕該次輸入，未見此例外導致程序退出。｜核對初始化時的狀態來源及列舉值轉換，未取得有效值前略過通知。

### 補丁、資源與紅線

- **[META-01] vendor ELF 改寫後未清理或驗證對應 .fsv_meta**｜`tools/build_rom.sh:352-354`、`tools/patch_vili_vendor_hals.py:422-426,451-465`、`tools/verify_rom_offline.py:40-75,96-104`｜composer 及音訊 ELF 原地覆寫，但 vendor 未納入殘留檢查。這輪實機目標旁未查到殘留。｜只對實際改寫的檔案清理對應 sidecar，並讓 vendor 單獨建置也執行檢查。
- **[META-02] security.capability 數量檢查可能錯誤通過**｜`tools/build_rom.sh:156-160,352-354,700-701`、`tools/verify_rom_offline.py:18-37,92-94`｜僅在複製後比一次。兩邊 getfattr 讀取錯誤可被吞掉並同得 0，補丁後驗證只檢查 security.selinux 是否存在。未證實屬性已遺失。｜分開處理讀取失敗和合法零筆，打包前再核對 vendor 的路徑及能力值。
- **[ELF-01] 音訊補丁找不到符號仍可顯示 PASS**｜`tools/patch_vili_vendor_hals.py:388-393,457-467`｜所有候選庫即使都跳過，仍可回傳成功，現有門檻僅保證找到檔案。｜分開記錄已修補、確認不適用及無法判定，要求預期的機型庫有明確結果。
- **[ELF-02] 音訊 stub 未受函式大小限制**｜`tools/patch_vili_vendor_hals.py:398-418`｜取得 st_size 後沒有核對寫入長度，若函式短於 stub 就可能跨過函式邊界。｜寫入前驗證架構、可執行區段、函式長度及原始指令，不確定即拒絕。
- **[ELF-03] QSPM 把多重 PLT 命中當作沒有符號**｜`tools/patch_sf_waits.py:20-28,164-165`、`tools/patch_qspm_waits.py:20-24`｜零命中及多重命中都拋 ValueError，模擬兩個入口時 check_only 實際回傳 True 並印出 already clean。｜只在確認沒有該入口時略過，多重命中需逐項驗證或報錯。
- **[INIT-01] 註解可令 core／hal 順序檢查誤判**｜`tools/build_rom.sh:279-288`、`tools/verify_rom_offline.py:198-202`｜兩處按未剔除註解的文字查找，測試以註解提及 core、實際 hal 先行且中間有其他指令，驗證仍通過。現機順序正確。｜只比對有效指令且限定同一啟動事件，加入註解和反序測例。
- **[INIT-02] 8 條 my_* 連結只驗證其中 2 條**｜`tools/build_rom.sh:40,140-147`、`init/zz_vili_port.rc:13-20`、`tools/verify_rom_offline.py:149-158`｜只明確核對 my_stock 和 my_product，其他 6 條缺失或指錯仍可通過此項。實機目前 8 條均指向正確。｜讓建立與驗證共用完整清單，逐一比對目標與標籤。
- **[RRO-01] overlay 目標套件檢查接受錯誤後綴**｜`tools/verify_rom_offline.py:225-235`｜結尾引號可選且沒有名稱邊界，使用原判斷式測試，期望 oplus 時亦接受 oplus.extra。｜解析 targetPackage 完整屬性值並作完全相等比較。
- **[POL-01] 三版 secilc 通過仍未檢查 neverallow**｜`tools/build_rom.sh:719,729-738`、[secilc 選項說明](https://manpages.debian.org/unstable/secilc/secilc.8.en.html)｜三次編譯均保留 `-N`，會停用 neverallow 檢查。現有專案 CIL 未查到禁授的 radio 規則。｜保留版本相容性檢查，另加 radio 禁授規則檢查並獨立驗證 neverallow。
- **[EOL-01] 工作樹及解壓器內嵌 PS1 使用 CRLF**｜`.gitattributes:1-3`、`AGENTS.md:66`、`flash_template/flash_helper.ps1:1-128`、`flash_template/0_Merge_and_Extract.bat:66`｜Git 索引為 LF，工作樹有 128 個 CRLF，解碼出的內嵌副本逐位元組相同。該 BAT 本身用 CRLF 符合規範。｜一次同步 PS1 和內嵌副本的 LF，保留 Windows PowerShell 5.1 所需的中文編碼辨識。

### 發布及診斷流程

- **[FLASH-02] 兩平台均未核對成品清單便切換槽位**｜`.github/workflows/build-rom.yml:253`、`flash_template/flash_helper.ps1:29-36,57-72,85-91`、`flash_template/Flash_Linux_macOS.sh:9-27`｜空檔也可通過存在檢查，未讀 BUILD_MANIFEST_SHA256.txt。切至 A 槽後才逐檔刷寫，中途失敗時槽位已改變。｜先驗證所有檔案型別、大小及摘要，確認完整寫入後才啟用目標槽。
- **[FLASH-03] PowerShell 預檢忽略 getvar 退出碼**｜`flash_template/flash_helper.ps1:57-72,75-82`｜讀取機型時只看合併輸出是否含 product=vili 對應行，即使命令失敗仍可能印出 CHECK_ONLY_PASS，後續 Invoke-Step 才檢查退出碼。｜取得機型後立即保存並檢查退出碼，將失敗、缺值或多值一律視為預檢失敗。
- **[CI-03] 雲端診斷可在反組譯失敗後繼續給出不完整結果**｜`.github/workflows/diag-vili.yml:100-104,142-147,423-426,549-553,591-592`｜多處 baksmali 失敗僅打印訊息或跳過，另有一處未檢查回傳值，缺少結果可能被當成沒有匹配。｜彙總每個必要 DEX 的處理結果，缺少必要產物時標記診斷失敗。
- **[CI-04] 增量建置未核對兩份快取的來源版本**｜`.github/workflows/build-rom.yml:111,122-136,161,203-206`｜兩份快取各寫 BASELINE_REVISION.txt，還原只驗分卷摘要，未比較版本或在成品記錄沿用分區來源。未見本次 Fix 5 快取錯配證據。｜記錄兩份基線與每個沿用分區的來源，發現不相容組合便停止建置。
- **[CI-05] 發布替換先刪舊版，失敗時可能失去可用版本**｜`.github/workflows/build-rom.yml:165-169,209-213,216-221,261-265`、`AGENTS.md:67`｜先刪原 release 和 tag，再建立及上傳。正式版分支只檢查發布開關及 super 是否存在，未在工作流核對實機驗收。此次沒有發布。｜先以獨立草稿驗證資產完整性，正式發布另設實機驗收條件並保留可回退版本。

## 疑似待驗證（不計入確診）

- **[BUG-06] AOD 高亮控制的畫面影響**｜`SmoothTransitionController-->hbmControl exception : java.util.NoSuchElementException`｜較早取樣見 7 次呼叫例外，僅憑此和顯示服務 AVC 不能判定息屏畫面故障。｜取得正常使用時的熄屏、喚醒及亮度切換時序，再核對呼叫路徑。
- **[BUG-10] 選用媒體庫缺失是否造成解碼或相機降級**｜`dlopen failed: library "libstagefrighthw.so" not found.`<br>`dlopen failed: library "libstagefright_softomx_plugin.so" not found.`<br>`dlopen failed: library "libAlgoProcess.so" not found.`｜實際載入失敗，但未找到配對的核心 crash，尚不清楚是否已有其他實作接替。｜在相同格式及鏡頭模式下比對實際選用的解碼器和相機錯誤。
- **[VERIFY-01] IMS 失敗是否導致 VoLTE 全失效或觸發 CNE 崩潰**｜BUG-03 的 `no ImsService available` 及 BUG-11 的 `NetworkCallback was not registered`｜兩條訊息來自不同程序，尚無同一請求的因果證據。｜按同一 SIM 的 IMS 綁定、註冊、通話承載及 CNE 請求識別碼逐段比對。
- **[VERIFY-02] 側指紋輔助陣列的映射警告**｜`overlays/ViliFrameworkOverlay/res/values/config.xml:361-368`，`failed to find resource 'array/config_sfps_sensor_props_0'`｜主陣列已映射，帶後綴的陣列是被引用的輔助資源。當次指紋 HAL deaths 為 0，未證實鍵名或型別錯誤。｜核對套用後主陣列解析值及實際側鍵識別結果。

## 核對範圍及未見異常項目

- **實機邊界**　`adb devices` 顯示 `c543703f device`，`su -c id` 為 `uid=0(root)`，SELinux Enforcing，`sys.boot_completed=1`。本次開機記錄為 01:27:39。logcat、dmesg、dumpsys 均在裝置端先過濾再截取。次數屬當時緩衝區內匹配行數，不代表獨立事件數或固定頻率。
- **致命事件**　最新 `/data/tombstones/tombstone_00` 為 01-01 19:31 的 sigcheck，最新 `/data/anr/anr_1528_2027-01-01-18-43-34-534` 為 01-01 18:43 的 system_server。均早於本次開機。未見新增原生 backtrace、ANR、watchdog 或 `CANNOT LINK EXECUTABLE`。Java 崩潰見 BUG-11。
- **服務狀態**　反覆 restarting 只見 traced。主相機、音訊、感應器及溫控服務均 running。`vendor-sensor-sh` 與 `vendor.nv_mac` 是 oneshot（後者見實機 `/vendor/etc/init/hw/init.target.rc:215-219`）。traced_perf、traced_relay、vendor.sxrauxd 設為 disabled。`qccsyshal_aidl-service` 由實機 `/system_ext/etc/init/vendor.qti.qccsyshal_aidl-service.rc:55-56` 在 hwservicemanager.ready=true 時停止，HIDL 1.2 仍 running。這些 stopped 狀態不單獨列故障。
- **硬體觀察**　相機枚舉 8 個裝置，4 個一般可見，含前後鏡頭。Bluetooth ON、NFC on、取樣時 Wi-Fi 關閉。GNSS provider 存在，定位回報計數為 0。Thermal HAL ready、狀態 0。未見足以證明指紋、光感、感應器、溫控失效由 AVC 引起的事件。未切換開關、撥號、拍攝、播放或做負載測試。
- **靜態範圍**　六個指定目錄共 40 個追蹤檔。19 個 .py 及 tools/oplus-ota 以記憶體 compile 檢查。2 個 Shell 腳本、兩份 workflow 的 18 段多行 run（以佔位符代入 Actions 表達式）通過 bash -n。兩份 YAML 可解析。Windows PowerShell 5.1 對 helper 和合併器內嵌 PS 解析均零錯誤。5 份 XML 可解析，亮度 107 個遞增門檻對 108 個 nits 值，兩個 RRO 均啟用。指定 LF 副檔名及 5 個 BAT 換行符合要求，PS1 例外見 EOL-01。
- **建置紅線**　`tools/build_rom.sh:41-43,771-786,789-804` 保留 SUPER_DEV_SIZE=9126805504、MAX_LOGICAL_TOTAL=9105000000 及六分區加總檢查。三個已改 JAR 的 oat 與 .fsv_meta 清理見 `tools/build_rom.sh:356-360,380-381`。KeKeMarket 保留檢查見 `tools/verify_rom_offline.py:211-212`。實機 `/system/etc/init/hw/init.rc:2223,2225` 為 core 先於 hal，`init/zz_vili_port.rc` 沒有啟用 early_hal。未見模板操作禁刷分區。未改動 SELinux，未執行建置、政策重編或刷機。
- **歷史對照 [BUG-01]**　01:19–01:21 的 Fix 4 紀錄曾有 OplusRadioAidl 的 `register index out of range (12 >= 5)` 和 `'try' block starts inside an instruction (7)`。本次實機 `/system_ext/framework/oplus-telephony-common.jar` SHA-256 為 `32b700787ea6082dfc8c860fa0c14d4fc4d3614bfab64d866665792111bee2b4`，與本機 Fix 5 候選一致，該副本的 `--check` 四項通過。取樣見 NR_NSA 及 primaryLevel 4，未再見原 VerifyError。此比對只確認該 JAR，未比對整個 super 或目視驗證訊號格。
- **舊報告保留**　可用 `git show 60cbf1c:diag/bug_report.md` 查閱原始 Fix 4 紀錄、BUG-08 先前的拒絕分布及 BUG-02 上一次開機暫時恢復的經過。前次離線未完成的 Wi-Fi、NFC、相機、音訊與定位狀態已補查。所有建議都尚未套用。

## 二次複核審查

**2027-01-02（Second-Opinion Auditor）** · 逐條對照 `60cbf1c` 工作樹程式碼覆核，並以 ADB root 只讀補證（全部過濾指令，無整份 log）。本區只增不刪，不改原報告文字。原報告的行號引用經逐一核對**全部準確**，以下只記差異與新增。**行號基準**：本區引用以 `git show 60cbf1c` 版本為準；審查期間工作樹出現平行 CNE 修復 WIP（`tools/fix_cne_network.py` 等，verify +34 行、build_rom.sh +4 行、zz rc +2 行純插入），對照當前工作樹時請先 `git show 60cbf1c:<path>` 或按插入量位移。

### A. 確認誤報／可忽略項目

- **[EOL-01] 降為可忽略**｜`.gitattributes:1` 的 `* text=auto eol=lf` 其實已涵蓋 `.ps1`（不在例外清單），工作樹 CRLF 只 checkout 殘留、git 比對時正規化故 `git status` 乾淨。實測全部追蹤的 `.py/.sh/.yml/.rc/.cil/.xml` **0 CRLF**；`flash_helper.ps1` 與 `0_Merge_and_Extract.bat` 內嵌 Base64 副本逐位元組相同；兩檔無 `&&`/`||`。PS 5.1 對 CRLF 與 UTF-8 BOM 均正常，AGENTS.md 紅線（指定副檔名 LF）已滿足。零功能影響，僅建議下次 `git add --renormalize .` 順手同步。
- **[VERIFY-02] 維持「疑似待驗證」定性正確**｜`overlays/ViliFrameworkOverlay/res/values/config.xml:361-373` 同檔確實定義了 `config_sfps_sensor_props_0`（368 行），主陣列引用關係成立；runtime 報找不到屬 ID 解析層疑問，維持觀察、不列確診。
- **CI-02 定性修正**（非誤報但性質要改）：bat 固定 4 卷失敗時是 **tar 解壓失敗 → exit 2 的安全中止**（合併階段即失敗，不會刷壞手機），屬「首次發布極可能直接撞牆的流程易失敗」而非資料風險。注意 super.img 為 sparse 經 zstd 後總卷數很可能 <4（`split -b 1900M` 產 3 卷），`0_Merge_and_Extract.bat:17` 只認 00–03 會直接報 Missing part-03。

### B. 根因或優先級修正

- **[OTA-01] 報告的 proto 定義錯誤，實際 bug 更嚴重**｜AOSP `InstallOperation.Type`：`MOVE=2`、`SOURCE_BSDIFF=6`、`ZERO=7`（非 6）。`tools/extract_local_payload.py:122` 把 **MOVE(2) 當 ZERO 靜默寫零**（輸出損壞仍 PASS，真 bug）；報告中「type 6 拋 Unsupported」其實是**正確行為**（6=SOURCE_BSDIFF 本來就不支援）；真正 ZERO(7) 同樣拋錯中止（安全）。修復方向不變但需改寫：`ZERO(7)`→寫零、`MOVE(2)`→明確報錯（需 source image），與 OTA-02 hash 驗證一併修。
- **[BUG-11] P0 → P1**｜實證 crash buffer 恰好 2 次（01:33:24 / 01:35:24）後服務穩定，無斷網證據、無後續復發。且 `CneApp.apk` 是 OnePlus 13 donor 遺產跑在小米 vili 的 QC CND 上，`requestNetwork` 被拒更可能是 donor CneApp ↔ 小米 CNE 配置不匹配。新增修復方向：評估直接移除／隱藏 donor CneApp（小米 vili 原生不走 OPPO CneApp 路徑）或 stub datacall agent，而不只是追權限。
- **[BUG-02] 定性為「已修復待上機」，從待修清單移出**｜實機 `su -c grep -n traced.relay /product/etc/build.prop` → `89:traced.relay_producer_port=vsock://-1:2010`，證實手機還是 Fix 6 之前的鏡像；repo 側 `build_rom.sh:598-600`（drop 清單）與 `verify_rom_offline.py:260-268`（空值門檻）均已到位。刷 Fix 5+ 後僅需回歸確認 traced 起動。
- **[BUG-04] 根因定案：HAL 服務根本不存在**｜實機 `dumpsys -l | grep -i charger` 零輸出 → `vendor.oplus.hardware.charger.ICharger/default` AIDL 未註冊於 servicemanager，查詢將**永不成功**（非時機問題）；BUG-08c 的 horae find 拒絕是同一根因。修復方向應改為：補 ICharger shim（若 base 可行）或令 `OplusBatteryServiceFeature` 靜默降級，限流重試無意義。
- **[BUG-03] 根因範圍收窄**｜實機 `/system_ext/priv-app/ims/ims.apk` 存在（含 lib/oat）且 `pm list packages | grep -ci ims` = 2 → **不是缺套件**，問題鎖定在框架選用的 IMS 綁定／HAL 介面不匹配（config_ims_package、AIDL 版本）。可少走「補 apk」彎路。
- **[BUG-05a] 缺檔實錘**｜實機 `/vendor/lib{,64}/hw/` 無**任何** `sound_trigger.*.so` → dlopen `sound_trigger.primary.lahaina.so` 必然失敗，audio_extn 路徑確定不可用；熱詞能否經 DSP HAL 另路提供仍待查，嚴重度維持 P1。
- **BUG-08a/08b/08c 確認屬實**｜對照 `sepolicy/vili_sepolicy.cil`：已授 `hal_camera_default`→`system_prop`（76 行）但拒絕是 `default_prop`、已授 `cameraserver`→`vendor_default_prop`（74 行）但拒絕來自 `audioserver`、`wifi_hal_prop` 無對應規則 → 三條 grant 與實際拒絕對不上，AVC 修復時要按實際鍵值補，不要沿用現有行。

### C. 新發現漏網之魚

- **[AUDIT-01] P2：qspm 庫缺檔時補丁與驗證雙雙靜默通過**｜證據：`tools/build_rom.sh:371` `if [ -f "$F" ]` 才 patch；`tools/patch_qspm_waits.py:57-58` 檔案不存在 → `not present (skipped)` → 續為成功；`verify_rom_offline.py:110-116` 對兩庫 `--check` 永遠 `check=True` 通過。若未來 donor system_ext 移除 `libupdateprof.qti.so`，整條鏈全綠但補丁從未發生。修復方向：build 與 verify 對「預期存在的庫」缺檔即報錯（與 ELF-01 同類）。
- **[AUDIT-02] P2：extract_local_payload.py 越界寫入被靜默截斷**｜證據：`tools/extract_local_payload.py:148-149` — `if write_off + len(chunk) > expected_sz: chunk = chunk[: expected_sz - write_off]`。manifest 操作長度與分區大小不一致時不報錯、悄悄截斷，再配合 OTA-02 無 hash 驗證 → 輸出損壞完全無聲。修復方向：越界即 `raise`，併入 OTA-01/02 同次修復。
- **[AUDIT-03] P2：propctx 衝突檢查可因缺檔靜默縮水**｜證據：`tools/verify_rom_offline.py:129` `pctx = [p for p in pctx if Path(p).is_file()]` — 任一分區的 `*_property_contexts` 意外缺失時檢查範圍縮水而不告警。修復方向：targets 涉及分區的 contexts 缺檔即 FAIL。

**複核通過、無新發現的高風險項（供覆蓋面存證）**：`tools/dexmethod.py`（ULEB/method_idx diff 重置/DEX header SHA-1+adler32/4-byte 對齊 padding 公式均正確）、`tools/patch_vendor_boot_v4.py`（`verify_output` 對 avb 殘留 assert）、`tools/patch_boot_uname.py`（嚴格 1-hit + VERMAGIC 回驗）、`tools/patch_camera_ext_waits.py`（`--check` 會對未補丁與 stale `.fsv_meta` FAIL）、LF/`&&`/`__pycache__` 追蹤狀態、`MAX_LOGICAL_TOTAL`/sparse magic 門檻、`zz_vili_port.rc` 無 `early_hal` 且 audio placeholder 由 `build_rom.sh:430` sed 替換。唯 vendor ELF 修補後缺 `.fsv_meta` sidecar 清理仍以 META-01 為準（實機 `find /vendor -name '*.fsv_meta'` 為 0 筆，屬檢查缺口而非實際殘留）。

### D. 最終建議優先修復 Top 3

1. **FLASH-01**（唯一 P0）：`Flash_Linux_macOS.sh` 模式嚴格驗證＋清除前二次確認，並把驗證移到任何 fastboot 寫入之前。
2. **OTA-01 + OTA-02 + AUDIT-02**（同檔一次修）：正確處理 `ZERO(7)`／拒絕 `MOVE(2)`、驗 manifest 分區 hash、移除靜默截斷。
3. **BUILD-02**（併 CI-01/CI-02/AUDIT 場景）：`targets` 規範化單一來源貫通 build/verify/pack/artifact 四處（含 workflow 預設 `product` 的隱患），發布分卷數依 `RELEASE_PARTS_SHA256.txt` 動態驗證後合併。

BUG-11 降 P1 進觀察名單；BUG-02 已修待上機；BUG-04/05a 屬 base vendor 層缺口（補 HAL 或降級處理）；其餘 P2 按原排序處理。

## 二次複核審查（獨立複核 B）

**2027-01-02 01:51–02:05 HKT（Second-Opinion Auditor）** · 基準：`60cbf1c` 原報告與上方同日複核區塊；實機 `c543703f` 運行 Fix 5 `e4d2d9f`（開機 01:27:39，SELinux Enforcing）。全程只讀並先過濾 logcat/dmesg/dumpsys，未改碼、未重啟、未刷機。本區只增不刪；與上方複核一致者不重複，只列更正、誤報與新增漏網項。

### 0. 先更正上方複核區塊的三處錯誤

- **[OTA-01] enum 數值更正（上方複核改錯）**｜上方複核稱 `MOVE=2、SOURCE_BSDIFF=6、ZERO=7`，與 AOSP 原檔不符。實查 `system/update_engine/update_metadata.proto:149-165`：`REPLACE=0、REPLACE_BZ=1、MOVE=2、BSDIFF=3、SOURCE_COPY=4、SOURCE_BSDIFF=5、ZERO=6、DISCARD=7、REPLACE_XZ=8`。原報告 OTA-01 正確：`tools/extract_local_payload.py:122` 把 `MOVE(2)` 當 `ZERO` 靜默寫零（輸出損壞仍 PASS），真正 `ZERO(6)` 反而被當不支援拋錯中止。修法應為 `otype == 6` 寫零、`otype == 2`（MOVE）明確報錯，**不可**按上方錯誤數值修改。
- **[BUG-11 / BUG-13] CneApp 來源更正**｜上方複核稱 `CneApp.apk` 是 OnePlus 13 donor 遺產，錯。`tools/build_rom.sh:155-156` 的 `vendor` 只由 `/mnt/base_vendor`（vili Infinity-X 4.2 底包）複製，donor 只提供 `system/system_ext/product/my_*`；`/vendor/app/CneApp/CneApp.apk` 屬 vili 底包 vendor app。真因是 donor system 的 privapp 白名單只列舊套件名 `com.quicinc.cne.CNEService`（見 BUG-13），不是 donor app 殘留，不應以「移除 CneApp」作主要修法。
- **[VERIFY-02] 由「疑似待驗證」升級為確診 Overlay 映射失效**｜上方複核維持觀察，但實機 `cmd overlay lookup android android:array/config_sfps_sensor_props` 回傳未解析引用 `@218169352`，`cmd overlay lookup android android:array/config_sfps_sensor_props_0` 直接 `Error: failed to get the resource android:array/config_sfps_sensor_props_0`，`cmd overlay dump com.viliport.overlay.android` 印 `W failed to find resource 'array/config_sfps_sensor_props_0'`。RRO 內的 `@array/...` 係對 target（`android`）套件解析，target 無此資源，證實映射已壞，見 BUG-16。

### A. 確認誤報／可忽略項目

- **[BUG-07] 自動亮度 — 非 port 軟體可修的 Bug，應移出 P1 待修清單**｜`mLightSensor=null` 屬實，但 HANDOFF §1 已完成決定性排除：記憶體載入 Infinity-X 4.2 原裝內核仍 49 感應器且缺同 8 個光感；A/B 槽 15 個底層分區 SHA-256 一致；registry 覆核顯示光感為 ROHM BU27030 @ I2C bus 2 / 0x38 且 `ADDR_NACK`，其他正常感應器在 bus 4/5/SPI、共用 `sensor_vddio` 電軌已開。屬硬體／底層固件層待原廠完整固件對照，繼續在 port 側修只會白工；建議移出 P1 至「外部待確認」。
- **[EOL-01] PS1 CRLF — 非 AGENTS.md 紅線，可忽略**｜`AGENTS.md:66` 僅強制 `.sh/.py/.cil/.rc/.xml/.yml` 為 LF、`.bat/.cmd` 為 CRLF，未列 `.ps1`；`.gitattributes:1` 的 `* text=auto eol=lf` 令索引為 LF、工作樹 CRLF（實測 128 個 CRLF、內嵌副本逐位元組相同），`git status` 視為乾淨；腳本有 UTF-8 BOM，PowerShell 5.1 解析正常。純倉庫整潔度，無功能影響。
- **[FLASH-03] 影響有限（備註）**｜`getvar product` 失敗時通常無 `product:` 行、`$prod` 為空仍會中止；只有「已輸出 `product: vili` 但退出碼非 0」的極端情況才會誤印 `CHECK_ONLY_PASS`。仍屬健壯性缺口，P2 合理，不必列 P0/P1。

### B. 根因或優先級修正

- **[BUG-11] P0 → P1；根因 = BUG-13（缺 privapp 白名單）**｜crash 真實但僅 01:33:24、01:35:24 兩次，PID 23170 自 01:35:24 起穩定存活至 01:58（逾 22 分鐘無第三次），非 system_server、非持續重啟、無斷網證據，P1 更合適。`dumpsys package com.qualcomm.qti.cne` 只授予 5 個普通權限（`INTERNET`、`ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE`、`RECEIVE_BOOT_COMPLETED`、`WAKE_LOCK`），它請求的 `READ_PRIVILEGED_PHONE_STATE`、`INTERACT_ACROSS_USERS`、`MAINLINE_NETWORK_STACK`、`CONNECTIVITY_USE_RESTRICTED_NETWORKS`、`PACKET_KEEPALIVE_OFFLOAD` 全部未授予；配合報告的 `QCNEJ/DataCallAgent: Unable to request network`，最可能是 `requestNetwork` 因缺特權拋 `SecurityException` → 120s 後 teardown 對未註冊 callback 呼叫 `unregisterNetworkCallback` → `IllegalArgumentException`。`tearDownDataCall` 未接住 `IllegalArgumentException` 只是二次缺陷，主修應是補 allowlist。
- **[BUG-04] 非誤報；維持 P1，但根因／影響需補正**｜`getIChargerService fail` 只是伴隨日誌，實際功能影響是 ColorOS 電池健康頁顯示「未安裝原廠電池，無法取得電池健康資訊」及「最大電池容量：取得失敗」（`CHECKLIST.md:70`）。實機 `/sys/class/oplus_chg/battery/` 不存在，只有標準 `/sys/class/power_supply/battery/{charge_full=3356000, charge_full_design=5000000, cycle_count=582}`。修復方向應為補 Oplus sysfs/HAL 相容，或讓 `com.oplus.battery` 改讀標準 sysfs 降級，單靠限流重試無效。
- **[BUG-05] 根因已定位到 UUID 與呼叫端**｜實機 logcat：`E EffectFactoryHAL: Error querying effect descriptor for 41f6c0f4-5d8f-11ec-bf63-0242ac130002: No such file or directory` → `W AudioFlinger: createEffect() error -2 from getEffectDescriptor`；呼叫端 PID 5548 為 `com.oplus.persist.multimedia`（uid 1000）。`/vendor/etc/audio_effects.xml` 與 `/system/etc/audio_effects.xml` 均無此 UUID／對應 library，即 ColorOS 系統服務要求 OPPO 專屬 effect，而 vili vendor 無此 effect；並非 AOSP 預設 effect 缺失。修復方向為停用該 caller 的 effect 建立或補對應 proxy/effect 條目，而非全面停用 effect。
- **[BUG-06] 由「疑似待驗證」升級為確診（併入 BUG-15）**｜`dumpsys display` 實見 `mDefaultDozeBrightness= 0.0`、`mScreenBrightnessDozeConfig=0.0`、`mDozeBrightnessSensorValueToBrightness= null`、`mBrightnessBucketsInDozeConfig=true`；配合用戶實測息屏／AOD 異常，並非只有 `hbmControl` `NoSuchElementException`。
- **[BUG-05a] 維持 P1，但屬 vili 底包 vendor 缺件**｜實機 `/vendor/lib{,64}/hw/` 完全沒有任何 `sound_trigger.*.so`；logcat 見 `E SoundTriggerMiddlewareImpl: Failed to add a SoundTriggerModule instance`（`at android.hardware.soundtrigger.V2_0.ISoundTriggerHw.getService`）與 `audio_extn_sound_trigger_set_parameters: str_params NULL`。缺件屬實且熱詞不可用，但非 ColorOS 單方可修，需評估從 stock vili vendor 補 HAL 或接受降級。

### C. 新發現的漏網之魚

#### P1

- **[BUG-13] CneApp（`com.qualcomm.qti.cne`）缺少 privapp 白名單 → BUG-11 崩潰真因**｜證據：實機 `/system/etc/permissions/privapp-permissions-qti.xml:31`、`/system/etc/permissions/privapp-permissions-oplus.xml:322`、`/system_ext/etc/permissions/privapp-permissions-oplus-common.xml:361`、`/product/etc/permissions/privapp-permissions-oplus.xml:322` 全部只列 `<privapp-permissions package="com.quicinc.cne.CNEService">`（舊名），全機 permission XML 無 `com.qualcomm.qti.cne` 或 `qtidataservices` 白名單；`dumpsys package com.qualcomm.qti.cne` 的 `install permissions` 只有 `RECEIVE_BOOT_COMPLETED/INTERNET/ACCESS_NETWORK_STATE/ACCESS_WIFI_STATE/WAKE_LOCK: granted=true`，`READ_PRIVILEGED_PHONE_STATE`、`INTERACT_ACROSS_USERS`、`MAINLINE_NETWORK_STACK`、`CONNECTIVITY_USE_RESTRICTED_NETWORKS`、`PACKET_KEEPALIVE_OFFLOAD` 未授予（`vendor.qti.iwlan` 同 sharedUser 亦同）。｜修復方向：在 system/product 權限 XML 為 `com.qualcomm.qti.cne` 補最小必要 privapp allowlist（對照原廠／底包，勿整包全授），建置時以 patch 注入並驗證 `dumpsys package` 已授予。
- **[BUG-14] 4K 錄影與 HEVC/VP9 硬體編解碼被 `debug.stagefright.ccodec=1` 隱藏**｜證據：實機 `/system/build.prop:207:debug.stagefright.ccodec=1`；`dumpsys media.player` 的 `c2.qti.*` 僅見 `c2.qti.avc.decoder`、`c2.qti.avc.encoder`，`c2.qti.hevc.decoder`、`c2.qti.hevc.encoder`、`c2.qti.vp9.decoder` 全數缺席，HEVC/VP9 只剩 `c2.android.hevc.decoder`、`c2.android.vp9.decoder` 軟解；`CHECKLIST.md:13,60,63` 用戶實測 4K 錄影失敗、YouTube 退化純軟解。｜修復方向：在 `build_rom.sh` 的 system `build.prop` 補丁移除或覆寫 `debug.stagefright.ccodec`（評估 `=4` 或移除此限制），重開機回歸 `c2.qti.hevc/vp9` 註冊與 4K 錄影／硬解。
- **[BUG-15] 息屏／AOD 背光被壓至 0／1.0**｜證據：`dumpsys display` 輸出 `mDozeBrightnessSensorValueToBrightness= null`、`mDefaultDozeBrightness= 0.0`、`mScreenBrightnessDozeConfig=0.0`、`mBrightnessBucketsInDozeConfig=true`；ColorOS 亮度下限為 `222.0 / 8191.0`，進 `DOZE` 時背光被壓到 `1.0`，`CHECKLIST.md:16,56` 記錄用戶實測息屏／AOD 異常且缺 `IDisplayPanelFeature`。｜修復方向：在 `ViliFrameworkOverlay` 或 ColorOS display config XML 補正確的 `config_screenBrightnessDoze`／doze 亮度尺度，回歸息屏、AOD、指紋喚醒亮度。
- **[FLASH-04] CI 發布包未附 `mke2fs.exe`／`mke2fs.conf`，Windows Clean 安裝的 mke2fs 主路徑永遠失效**｜證據：`.github/workflows/build-rom.yml:250-251` 只下載 Google `platform-tools-latest-windows.zip`（不含 mke2fs），repo `git ls-files` 無 mke2fs，`flash_template/` 只有腳本；`flash_template/flash_helper.ps1:96-118` 期待 `platform-tools\mke2fs.exe` 與 `mke2fs.conf`，缺檔即 `$metaOk=false` 改走 `fastboot erase metadata`；`README.md:22` 卻標示 Windows mke2fs 修復已完成（本地舊包有 mke2fs.exe 只屬手動遺留，CI 新包不會有）。｜修復方向：release workflow 明確下載並打包 `mke2fs.exe` + `mke2fs.conf` 到 `platform-tools/`，納入 `BUILD_MANIFEST_SHA256.txt`，並在無網路環境驗證 Clean 安裝。

#### P2

- **[BUG-16] `ViliFrameworkOverlay` 的 `config_sfps_sensor_props` 引用失效（RRO 映射損壞）**｜證據：`cmd overlay dump com.viliport.overlay.android` → `W failed to find resource 'array/config_sfps_sensor_props_0'`；`cmd overlay lookup android android:array/config_sfps_sensor_props` → `@218169352`；`cmd overlay lookup android android:array/config_sfps_sensor_props_0` → `Error: failed to get the resource android:array/config_sfps_sensor_props_0`。`overlays/ViliFrameworkOverlay/res/values/config.xml:361-373` 將 `_0` 定義在 overlay 自身，但 RRO 的 `@array/...` 參照對 target 解析，故取不到。｜修復方向：把 4 個 `<item>`（displayId/x/y/radius）直接內聯到 `<array name="config_sfps_sensor_props">`，或參照確實存在於 target 的資源，改完以 `cmd overlay lookup` 驗收。
- **[AVC-01] `vendor_hal_perf_default` 高頻讀取 `hal_camera_default` 的 `/proc/<pid>/cmdline`、`comm` 被拒（logcat 46 筆）**｜證據：`01-02 01:44:58.326  1137  1137 W perf@2.2-servic: type=1400 audit(0.0:7125): avc: denied { read } for name="cmdline" dev="proc" ino=321058 scontext=u:r:vendor_hal_perf_default:s0 tcontext=u:r:hal_camera_default:s0 tclass=file permissive=0`（同類 `comm` 亦有）。｜修復方向：精準 allow `vendor_hal_perf_default hal_camera_default (file (read open getattr))` 或 dontaudit；先確認是否影響相機效能調度再選 allow/dontaudit。
- **[AVC-02] `com.heytap.market` 舊資料標籤 `app_data_file` AVC 仍在（dmesg 106 筆）**｜證據：`avc: denied { search } for comm="CC-Scheduler-3-" name="com.heytap.market" dev="dm-6" ino=26444 scontext=u:r:priv_app_36:s0:c512,c768 tcontext=u:object_r:app_data_file:s0:c103,c257,c512,c768 tclass=dir permissive=0 app=com.heytap.market`；即 HANDOFF Fix 4 記錄的髒刷遺留舊 context，原報告 P2 漏列。｜修復方向：restorecon／精準標籤遷移該目錄，或經用戶同意清除 `com.heytap.market` 舊資料。
- **[AVC-03] `priv_app_36` 高頻查詢 `vendor.qti.hardware.perf::IPerf` hwservice 被拒（多 PID 重複）**｜證據：`01-02 01:44:47.286   616   616 E SELinux : avc: denied { find } for interface=vendor.qti.hardware.perf::IPerf sid=u:r:priv_app_36:s0:c512,c768 pid=28121 scontext=u:r:priv_app_36:s0:c512,c768 tcontext=u:object_r:vendor_hal_perf_hwservice:s0 tclass=hwservice_manager permissive=0`。另 `system_app`（pid 5548，com.oplus.persist.multimedia）查 `vendor.qti.hardware.qconfig::IQConfig` 亦被拒，同屬零星噪音。｜修復方向：加 `(dontaudit priv_app_36 vendor_hal_perf_hwservice (hwservice_manager (find)))` 等精準 dontaudit，不改 radio 禁區。

### D. 最終建議優先修復 Top 3

1. **FLASH-01（唯一 P0，資料損失風險）**：`flash_template/Flash_Linux_macOS.sh:6,21-32` 在無參數／誤拼時仍清 userdata+metadata；先把模式白名單與確認移到任何 fastboot 寫入前，未知值直接 exit。
2. **BUG-13 + BUG-11（P1，已定位真因）**：為 `com.qualcomm.qti.cne` 補正確 privapp allowlist（權限 XML patch），回歸 01:33／01:35 的 CNE 崩潰與 `Unable to request network`；不需移除 vili 底包 CneApp，也無需 SELinux radio 放行。
3. **BUG-14（P1，一行 prop 即可解鎖）**：移除／覆寫 `/system/build.prop:207` 的 `debug.stagefright.ccodec=1`（評估 `=4`），回歸 `c2.qti.hevc/vp9` 註冊、4K 錄影與 YouTube 硬解。

次優先：**FLASH-04**（release 補 mke2fs）、**BUG-15**（AOD doze 亮度）、**OTA-01/OTA-02**（解包器，注意原報告 enum 正確）、**BUILD-02**（targets 規範化）、**BUG-16**（overlay 內聯資源）。其餘依原報告 P2 排序處理。

## 補充檢查：藍牙耳機彈窗與 ColorOS 生態適配（2027-01-02 14:04–14:14）

**裝置**：`c543703f`（Fix 5 開機中，uptime 12.6h；14:1x 中途離線）。**只讀過濾檢查，未改碼。** 對應截圖：`Screenshot_2027-01-02-14-02-26-29…jpg`（OPPO Enco X3 媒體／音頻設備面板）。

### 新發現

- **[SYS-01] P1：`com.oplus.melody`（Melody app）被去膨脹清單誤刪 → 耳機彈窗、耳機控制、生態 Provider 全部失效**｜證據：
  - `tools/build_rom.sh:235-241` 的去膨脹清單包含 `Melody`，會 `rm -rf "$TREE/system/my_stock/del-app/Melody"`。
  - 實機 `pm path com.oplus.melody` 無輸出、`/my_stock/del-app` 無 Melody、`find /system /product /system_ext /my_stock /my_product -iname "*Melody*"` 零結果。
  - 連上 Enco X3 後 logcat：
    `W SystemUi--QuickSettings: EarphoneController-->registerCallback: error = java.lang.SecurityException: Failed to find provider com.oplus.melody.provider.EarphoneControlProvider for user 0`
    `E ActivityThread: Failed to find provider info for com.oplus.melody.providers.MelodyProvider`
    `E ActivityThread: Failed to find provider info for com.oplus.melody.devicecard.MyDeviceProvider`
    `D OplusBenchHelper: isInBenchMode ... pkgName=com.oplus.melody`（全 buffer 37 次，每次藍牙事件都嘗試啟動缺失 app）
  - 截圖面板其實是控制中心點擊裝置卡後由 SystemUI 啟動的 `com.heytap.mydevices/com.oplus.mydevices.bluetooth.PluginPanelHostActivity`（14:02:22.483 START、14:02:23.206 Displayed、14:02:28 關閉），內裡是通用 `BluetoothDeviceDetailPanelFragment`（`bindLinksPreferenceContainer fragment=null`），不是完整 Enco 生態彈窗；14:02:05–14:02:22 連線期間沒有任何自動彈窗 activity 被啟動，因為本應由 `com.oplus.melody` 提供的 provider/彈窗入口不存在。｜修復方向：把 `Melody` 從 `tools/build_rom.sh` 去膨脹清單移除（保留 donor `/my_stock/del-app/Melody`），增量重建 `system`；驗收 `pm path com.oplus.melody` 有路徑、三個 provider 註冊、SystemUI `EarphoneController` 無 SecurityException、Enco X3 連線有彈窗及耳機控制。
- **[SYS-02] P2：`com.oplus.framework.network.drs` 的 `DRS_CHANNEL` service 不存在，造成多個系統 app 每次 bind 卡 5 秒**｜證據：`ActivityManager: Unable to start service Intent { act=com.oplus.framework.network.drs.action.DRS_CHANNEL xflg=0x4 pkg=com.oplus.framework.network.drs mCallingUid=10217 } U=0: not found`（全 buffer 28 次）；`E DRS_SDK_COMMON_IPC_CLI: connectFailed: Service, took 5011.298592ms`（`com.heytap.accessory`、`com.coloros.weather2`、`com.heytap.openid` 等）。｜修復方向：檢查 `com.oplus.framework.network.drs`（v1.0.25）是否缺 service 元件或需由其他套件提供，否則在 DRS SDK 呼叫端停用/縮短 timeout。
- **[SYS-03] P2：其他生態元件／權限缺口（次優先）**｜證據：
  - `com.heytap.mydevices`：`NEARBY_WIFI_DEVICES: granted=false`；`com.oplus.linker`：`BLUETOOTH_SCAN: granted=false`、`ACCESS_COARSE_LOCATION: granted=false`、`ANSWER_PHONE_CALLS: granted=false`（可能影響 O+互聯／跨屏／通信共享發現，未見 SecurityException 實證，需開功能實測）。
  - `com.heytap.mydevices` 日誌 `isAppInstalled fail: com.oplus.health`（`Health` 同在 `build_rom.sh:237` 去膨脹清單被刪）；其餘 `smarthome`/`padconnect`/`lumo`/`linkcn`/`ipemanager`/`deviceapp`/`ebadge` 為未安裝的選配生態 app。
  - `com.heytap.accessory` 每 ~3 秒輪詢 `D AudioManager: isBluetoothScoOn()=false, calling application:com.heytap.accessory`（buffer 52 次）；另 `avc denied { read } bluetooth_prop`（`platform_app`）及 `vendor.qti.hardware.perf2.IPerf` SELinux denied、DRS bind 超時。
  - 缺失 provider 統計（logcat）：`com.oplus.romupdate.provider.db` 196 次、`com.oplus.statistics.provider` 56 次、`com.platform.usercenter.vip` 36 次、`com.nearme.instant.platform.sharedDataCentre` 28 次等，多屬已移除 OTA／統計／Instant app 的非致命查詢。
- **藍牙底層本身正常**：14:02:05–14:02:06 Enco X3 ACL/A2DP/HFP 連線成功，Oplus Bluetooth stack `bt_device_interop` 正常匹配 Enco X3，`oplus_3rd_earbud_echo` 有 ACL 通知；問題集中在上層 `com.oplus.melody` 缺失，不是藍牙 HAL／配對失效。

## Fix 8 全面修復與實機狀態更新（2027-01-02 17:45 HKT）

**實機基準**：`c543703f`（Fix 6 `82e3fd5`，開機約 2h56m，Root 正常、Enforcing）。用戶確認**物理拆除 NFC 及閃光燈／手電筒硬件**，相關報錯一律排除（`⏭️ 硬件已拆除，排除`），不修改 SELinux 或共用框架。Fix 8 基於 Fix 7 `7bb6bfc` 整合。

| 編號 | 狀態 | 根因與處置（對應 Commit） |
|---|---|---|
| **TASK-1** 通訊錄 `StackOverflowError` | 🟡 已修改待上機 | `Contacts.apk` `d65.n()` 在 `Settings.System.DarkMode_BackgroundMaxL_System` 為 `null` 時以 `-1.0f` 哨兵無限遞迴（`NightModeUtils.kt`）；新增 `init/vili_boot_defaults.sh` 僅於空值時補預設 `8.0`（`4ef73db`） |
| **TASK-2** (`BUG-05`) AudioFlinger `error -2` | 🟡 已修改待上機 | 2,619× 全數查詢 UUID `41f6c0f4-5d8f-11ec-bf63-0242ac130002`（`AudioEffectCenter.apk`）；停用 `audiox_support` / `audioeffect_support` / `effect.combined`，保留 `dualspk_support`（`28de4ca`） |
| **TASK-3** (`BUG-05a`) SoundTrigger | ⚠️ 安全降級 | `vili` vendor 無任何 `sound_trigger*.so` 且 VINTF 無 `ISoundTriggerHw`；`patch_services_soundtrigger.py` 已確保僅開機記錄一次即止，不影響錄音、通話與語音輸入 |
| **TASK-4** (`BUG-03`) VoLTE / IMS | ⏸️ 受外部條件阻塞 | `android.uid.qtiphone` 共用 OnePlus `platform` 簽名（`E4980240...BF9E`），禁止混換 Infinity-X APK 或繞過簽名；須合法同簽名 ColorOS 15/16 HIDL `ims.apk` |
| **TASK-5** (`BUG-04`) `getIChargerService fail` | 🟡 已修改待上機 | `oplus-services.jar` 新增第 5 號補丁短路 `OplusBatteryServiceFeature.ensureConnect()Z` → `return false`，消除 20,760× 失敗查詢（`a11a255`）；不硬編碼電池健康度 |
| **TASK-6** (`BUG-07`) 自動亮度 | 🟡 待亮屏複測 | **更正**：不再判定為硬件故障；Fix 6 實機 `tcs3701`（`0x33`/`0x34`）已枚舉並回報 42 筆事件（66/56/48/21 lux），前次取樣螢幕為 OFF，刷 Fix 8 後須亮屏實測 |
| **TASK-7** (`BUG-14`) 4K/HDR 硬解 | ✅ 配置已驗證 | Fix 6 實機 `debug.stagefright.ccodec=4`，13 個 `c2.qti.*` 以 `rank: 256` 註冊；`media_profiles_lahaina.xml` 具 `3840x2160`（前鏡硬體無 4K） |
| **TASK-8** (`SYS-01`) Fix 7 生態與髒刷補裝 | 🟡 已修改待上機 | Fix 7 `system_a` 含全部 10 個非空 APK；新增 `tools/install_delapps_dirty.py`（`--check` 只讀、`--install` 選用冪等補裝，`3136e25`） |
| **TASK-9** (`BUG-09`) `DmtpClient` `radio` AVC | 🟡 已修改待上機 | 12,274× `default_android_hwservice` + 3,715× `default_android_service` 來自 `DmtpClient` 3 秒重試；停用 `oplus.software.radio.virtualmodem_support` 根除輪詢，零放寬 `radio` SELinux（`28de4ca`） |
| **TASK-10** 工具鏈靜態缺陷 | ✅ 已修復且離線驗證 | `BUILD-01`、`XML-01`、`META-01/02`、`OTA-03`、`ELF-01/02/03`、`AUDIT-01/03`、`INIT-01/02`、`RRO-01`、`POL-01`、`FLASH-02/03` 全部修復並通過語法/AST/單元測試（`3da090d`） |
| **NFC / 閃光燈**（`BUG-08a` 等） | ⏭️ 硬件已拆除，排除 | 用戶已物理拆除 NFC 與閃光燈／手電筒硬件 |

## Fix 8 Final 最終整合追加紀錄（2027-01-02 18:45 HKT）

承接 [diag/fix8_research.md](fix8_research.md) 第二輪實機與 DEX 審計成果，整合以下修復與工具（**回退映像** `scratch\vili-fix8\super.img`，CI `53282028617`，SHA-256 `88be9aa8...` 完整保留）：

| 任務 | 狀態 | 具體變更與證據（Commit） |
|---|---|---|
| **TASK-A** `del-app` 補裝工具 | ✅ 工具已修復且單元測試 PASS | 修正 `Melody` → `com.oplus.melody`、`OplusDocumentsReader` → `andes.oplus.documentsreader`；新增純 Python AXML 解析器（免 `aapt2`）、`--check`/`--install` 共用解析、拒絕盲裝與安裝後複查 user 0；7/7 離線模擬測試通過（`aaabf0a`） |
| **TASK-B / F** 電池 HAL 輪詢與 `TheiaUtil` NPE 風暴 | 🟡 已修改待上機 | `patch_oplus_services.py` 新增第 6 號 `OplusBatteryService.getDataFromHalByOldInterface(J)V` → `return-void`（消除每次廣播 18× 無效 Oplus `ICharger` 輪詢）與第 7 號 `TheiaUtil.notePowerkeyProcessStagePoint(Ljava/lang/String;)V` → `return-void`（消除 165×/8k 行 `ProjectManager` NPE）；新增唯讀 `tools/check_battery_health.py`（`7ef4305`, `cce1179`）。7/7 補丁測試＋DEX 4-byte 對齊 PASS |
| **TASK-C** `com.heytap.market` DE 標籤 | ✅ 診斷與 opt-in 工具 PASS | 新增 `tools/fix_market_de_selinux.py`（實機只讀確認 `12/12` 不符：`app_data_file` vs CE `privapp_data_file`）；`--apply` 須明確帶 `--confirm-relabel-market-de`，僅對單一 DE 目錄 `chcon -R`；5/5 安全護欄單元測試通過（`ea34233`） |
| **TASK-D** AudioX 精準停用 | 🟡 已修改待上機 | 依 `AudioEffectCenter.apk` `Lf0/b;.d()/.e()` 位元組碼，保留通用 `oplus.software.audio.audioeffect_support`，僅停用 `audiox_support` 與 `effect.combined`（保留 `dualspk_support`）並於 `verify_rom_offline.py` 反向驗證（`ea593c4`） |
| **TASK-E** 自動亮度與 AOD | 🟡 待亮屏複測 | Fix 6 `OplusAutomaticBrightnessController` 喚醒已見 `3751.316 -> 4449.3438`，`tcs3701` `realTimeLux=21.0 finalLux=24.0`；保留既有 RRO 曲線與 Doze `0.062992126` |
| **TASK-G** SoundTrigger | ⚠️ 安全降級（留待 Fix 9） | 公開參考樹為 Audio HAL 6.0，實機為 32-bit Audio HAL 7.0，缺相容 `sound_trigger.primary.lahaina.so`、`android.hardware.soundtrigger@2.3-impl.so`、VINTF 與合法模型；維持安全降級 |
| **TASK-H** VoLTE / IMS | ⏸️ 受外部條件阻塞（留待 Fix 9） | 槽 0 同時見 `mImsRegistered=true` 與 `MmTel Voice=false`，donor `ImsRadioHalFactory` 無 HIDL 分支；嚴守紅線不混換 APK、不動基帶 |
