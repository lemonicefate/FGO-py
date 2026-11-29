# FGO-py — Web UI Fork

以 [hgjazhgj/FGO-py](https://github.com/hgjazhgj/FGO-py) 為基礎的獨立分支，著重於跨平台部署、手機遠端操作與實機 Android 相容性。

本專案不是官方 FGO 客戶端，也不是上游 FGO-py 的官方發行版。

## 專案目的

保留 FGO-py 原有的智慧戰鬥、隊伍設定及關卡導航能力，降低對桌面 GUI 和模擬器的依賴。希望在 Windows 電腦或 Linux 主機上執行同一套程式，透過瀏覽器查看遊戲畫面、操作裝置、管理任務，並在需要時人工接管。

## 功能與開發進度

- [x] Stage OCR 數字誤判修正、同一畫面關卡數字一致性檢查及有限次重試
- [x] Attack 按鈕點擊失敗重試、指令卡辨識失敗安全停止
- [x] 不依賴 Qt 的 Headless Web UI，支援桌面及手機瀏覽器
- [x] 手動截圖（預設）、選擇性自動更新及 JPEG 預覽頻寬優化
- [x] 遠端點擊、拖曳、任務控制與安全人工接管
- [x] 沿用上游支援的關卡導航、任務佇列及隊伍設定
- [x] ADB 裝置查詢效能優化、修正背景輪詢造成的按鈕反灰
- [x] 選配 Tailscale HTTPS 授權閘道（不啟用 Funnel）
- [x] Windows 登入啟動器、Linux systemd 使用者服務部署說明
- [x] uv / Python 3.11 跨平台鎖定依賴與安裝腳本
- [x] CI Actions 完整 SHA、uv 0.13.10 wheel 雜湊驗證、封存不受支援的舊手動 workflow
- [x] 台服 MyCard Android 套件辨識
- [x] Windows MuMu 與 Linux Xperia XZ3 單場自動戰鬥實機驗收（XZ3 使用手動設定的 16:9）
- [ ] 自動偵測畫面比例，必要時套用上游 16:9 適配
- [ ] 任務前自動喚醒、結束後恢復自然休眠及異常復原
- [ ] 補齊實機關卡導航、拖曳位移、停止／重啟與失敗情境驗收
- [x] Linux FGO 閘道：Tailnet 內缺少專屬 capability 的裝置 IPv4 實際拒絕驗收（200 → 403 → 200，政策已還原）
- [ ] Windows / Linux 真實重新開機、Windows 閘道未授權裝置與 IPv6 實際負向驗收
- [ ] 評估獨立 OCR 分支的影像 fallback
- [x] 單一修補版 OpenCV 4.11.0.86 候選環境完成 Windows／Linux 單場戰鬥及 CI 驗收
- [ ] 追蹤 Airtest／pponnxcr 上游相依宣告，移除暫時性覆寫
- [ ] 修復舊選配 GUI Web 橋接的裝置競態、快取、事件同步及座標邊界後，才評估重新啟用（本版停用；Headless 與原桌面 GUI 不受影響）

勾選表示功能已實作或所述驗收已完成，不代表每項功能均已在所有裝置、地區及情境完成實機驗收。其他活動地圖的自動導航不在目前 MVP 範圍。

## 快速開始

支援的開發及驗收環境為 Windows x86-64、Linux x86-64、Python 3.11。先依 [uv 官方文件](https://docs.astral.sh/uv/getting-started/installation/) 安裝經驗證的 uv 0.13.10 或後續修補版本，並準備已獲本人授權的 ADB 裝置。

### Windows

在專案根目錄執行 `install.bat`，完成後執行 `start.bat`。

### Linux

先依發行版安裝 ADB、libGL、GLib 等原生依賴，再以一般使用者執行：

```sh
sh install.sh
sh start.sh
```

開啟本機瀏覽器 <http://127.0.0.1:15000/>，選擇已授權的裝置。預設不會自動連線或開始遊戲任務。原版 Qt GUI 為選配；完整步驟與已知相依限制見 [跨平台安裝說明](docs/web-ui-uv-install.md)。

若手機比例不相容，先停止任務並依 [上游非 16:9 螢幕說明](https://github.com/hgjazhgj/FGO-py/blob/7b0cb32ff8ee8207715f4ea1084c1a86b5412d1f/readme.md#非169屏幕-non-169-display) 進行適配，重新啟動遊戲及連線。此版尚未自動改變解析度或管理螢幕電源。

## 遠端操作與安全

新版 Headless 控制台僅監聽 IPv4 loopback。本機免金鑰設計信任同一主機的程序，固定請求標記不是身分驗證。請勿直接對 LAN 或網際網路開放控制台。上游舊版 `fgo.py web` 因未驗證的網路入口及不安全的設定解析已停用；請改用 `fgoHeadless.py` 或 `start.bat`／`start.sh`。舊 Docker Web 範例不再適用，原桌面 GUI 與 CLI 保留；舊選配 GUI Web 橋接（`FGO_REMOTE_WEB=1`）因裝置競態暫停發布，請改用獨立 Headless 控制台。

選配遠端操作請使用 [Tailscale 授權閘道說明](docs/web-ui-tailnet-access.md)，設定自己的裝置授權及專用 capability；建議採最小權限，不開啟 Funnel。勿公開設定檔、裝置序號、遊戲截圖、私人日誌或網路資訊。

## 文件與驗收

- [Windows 驗收紀錄](docs/web-ui-windows-acceptance.md)
- [Windows 登入啟動](docs/web-ui-windows-startup.md)
- [Linux 使用者服務與實機驗收](docs/web-ui-linux-service.md)
- [上游完整使用說明](https://github.com/hgjazhgj/FGO-py/blob/7b0cb32ff8ee8207715f4ea1084c1a86b5412d1f/readme.md)
- [Issue / TODO 追蹤](https://github.com/lemonicefate/FGO-py/issues)
- [MVP 資安審查與已知風險](docs/security-review.md)

## 風險與免責

使用自動化工具可能違反遊戲服務條款，並造成帳號處分或遊戲資源損失。請自行確認適用條款及承擔使用風險。本專案不保證所有關卡、地區與裝置均可正常運作；遇到未確認的遊戲狀態應停止並人工處理。

## 授權與致謝

程式碼沿用上游 **GNU Affero General Public License v3（AGPLv3）**，保留原始 [LICENSE](LICENSE) 與著作權聲明。散布修改版及透過網路提供修改版服務時，請遵守授權條款（包括適用的對應原始碼提供義務）。

上游已聲明 `FGO-py/fgoImage/servant/` 圖像來自[茹西教王的理想鄉](https://kazemai.github.io/fgo-vz/)，`FGO-py/fgoImage/class`、`FGO-py/fgoImage/material` 的圖示及 `FGO-py/fgoMetadata.py` 的部分資料來自 [Mooncell](https://fgo.wiki/)。這些第三方素材依上游聲明不納入程式碼開源授權；本 fork 不變更其權利歸屬，也不授予額外使用權。

特別感謝 **[hgjazhgj/FGO-py](https://github.com/hgjazhgj/FGO-py)** 原作者及所有上游貢獻者，提供智慧戰鬥、影像辨識、Android 控制與跨平台架構。本 fork 在其基礎上延伸，原有功能及成果應歸功於上游。若本專案對你有幫助，也歡迎支持原專案。
