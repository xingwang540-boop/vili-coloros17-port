# Xiaomi 11T Pro (`vili`) — ColorOS 17 + SukiSU Nova Port

> [!CAUTION]
> **⚠️ 未整好／開發測試中，切勿下載刷機！（Work In Progress — DO NOT FLASH YET）**
>
> 本項目目前仍喺 **小米 11T Pro (`vili`) 實機除錯階段**，仲未係完成品，唔適合日常使用！
>
> - 現有 `v1.0.0` 已標記為 **Pre-release（舊版測試包）**，未包含最新嘅開機修復（`/dev/ion` SELinux 標籤修復）、Windows `mke2fs` / 合併解壓修正，同埋尚待修復嘅「設定 → 關於本機」卡死等問題。
> - **請耐心等候我哋喺實機全部修復並驗證完成後，先至會發布正式版！**
>
> ---
>
> **This ROM port is currently a work in progress under active real-device debugging and is NOT ready for daily use or public flashing.**
>
> - The current `v1.0.0` release has been marked as a **pre-release** and is an **outdated test build** missing recent boot fixes (`/dev/ion` SELinux file context), Windows flasher/extractor fixes, and ongoing post-boot bug fixes (such as the Settings → About Device freeze).
> - Please wait for a verified stable release before flashing.

## 當前進度 / Current Status

- [x] 可成功開機進入 ColorOS 17 (Android 17 / SDK 37) 桌面（實機已驗證）
- [x] `/dev/ion` 與 `/dev/socket/oplus_dnsproxyd` SELinux file_contexts 修復
- [x] Windows 一鍵合併解壓腳本與 `metadata` `mke2fs` 格式化修復
- [x] GitHub Actions 快取增量編譯流程（Option B）就緒
- [ ] 「設定 → 關於本機」卡死問題排查與修復（進行中）
- [ ] 全面實機功能測試（顯示、觸控、音效、Wi-Fi、流動網絡、指紋、相機、充電、SukiSU Nova）
- [ ] 發布正式完整版 Release
