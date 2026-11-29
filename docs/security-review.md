# MVP 公開前資安審查

範圍：新版 Headless 控制台、Tailscale 閘道、舊 GUI 橋接、依賴鎖定及本次公開差異。不包含完整上游、作業系統、Android、Tailscale 服務或第三方套件源碼審計。本文件不是安全保證。

## 公開差異與隱私

- 開發歷史含本機環境細節，因此不直接推送開發整合分支；公開分支以現有 fork master 為唯一父提交，整理經清理的最終差異。
- 本機部署路徑、實際 Tailnet 網域與裝置資訊不進入公開差異；設定範本維持占位符，實際配置與日誌不得提交。
- 保留上游 LICENSE 與第三方素材權利聲明，不新增遊戲截圖或素材。

## 控制介面安全邊界

- Headless 綁定 IPv4 loopback，限制 Host、Origin、固定請求標記、請求大小；手勢與任務經控制器驗證。固定標記不是秘密或身分驗證，同主機程序屬信任邊界。
- 遠端閘道預設停用，僅綁 loopback；需 Tailscale Serve 專用 app capability、明確 Host、Origin、路徑白名單及 JSON POST。只轉送固定 loopback 上游。不應使用 Funnel、直接 LAN 綁定或其他代理繞過授權。
- Tailnet 全裝置授權不是最小權限；公開部署建議使用限制裝置及身分的政策。Linux 閘道已完成真實 Tailnet 裝置缺少 capability 的 IPv4 負向驗收，仍須補齊 Windows 閘道及 IPv6 情境。
- 舊選配 GUI Web 橋接本版停用；不影響原桌面 GUI。原上游 Web 入口存在未驗證的網路暴露、不安全的設定解析及 HTTP 第三方腳本，因此已停用：CLI 拒絕啟動、直接呼叫 server main 拒絕監聽、WSGI 路由回應 410；歷史原始碼保留，設定解析亦改為 literal_eval。舊 Docker Web 範例不再適用，請遷移至 Headless。
- 新版控制台未設任意命令執行或檔案上傳 API；此結論限已審視的控制路徑，不表示無其他可利用缺陷。

## 依賴掃描（2026-11-29）

以 OSV PyPI batch 查詢 `uv.lock` 中 72 組公開套件名稱／版本。最初有 3 組命中：

| 套件 | 版本 | Advisory | 處置 |
|---|---|---|---|
| opencv-python | 4.6.0.66 | [GHSA-qr4w-53vh-m672](https://github.com/advisories/GHSA-qr4w-53vh-m672) | 候選 lock 已移除 |
| opencv-contrib-python | 4.6.0.66 | [GHSA-cxjf-x6jp-p7mc](https://github.com/advisories/GHSA-cxjf-x6jp-p7mc) | 候選 lock 已升至 4.11.0.86 |
| tqdm | 4.66.1 | [GHSA-g7vv-2v7x-gj9p](https://osv.dev/vulnerability/GHSA-g7vv-2v7x-gj9p) | 已更新至 4.66.3 |

OpenCV 的兩個套件公告對應同一 libwebp 漏洞；修補版本從 4.8.1.78 起。Airtest 1.3.2 目前限制 contrib 版至 4.6.0.66，不應直接覆寫解析限制或混裝不同版本。現有正常截圖路徑不提供任意網路影像上傳功能，但不能因此宣稱漏洞不可利用；不要載入來源不可信的圖片。正式發行前應驗證安全版本、單一 cv2 供應來源及 Windows／Linux／實機相容性，或明確記錄剩餘風險的接受決策。

### OpenCV 相容性實驗（2026-11-29）

- 最新 Airtest 1.4.3 的 PyPI metadata 仍將 OpenCV contrib 上限設為 4.6.0.66；pponnxcr 2.1 另要求 opencv-python。單純升級 Airtest 無法解除限制。
- 獨立 Windows 測試環境以明確的實驗性 resolver metadata 調整，僅安裝 opencv-contrib-python 4.11.0.86，保留 NumPy 1.26.3 與 Airtest 1.3.2。OpenCV、Airtest、OCR 套件均可匯入，61 項 Python 回歸通過；查詢 OSV 時該 OpenCV 版本無命中。
- 原始 wheel metadata 的 uv pip check 仍回報兩項不相容（Airtest 版本上限、pponnxcr 要求另一發行套件）。這不是正式受支援的相依組合。維護者已同意試行有文件紀錄的相依覆寫；候選 PR lockfile 改為單一 contrib 4.11.0.86。Windows 留存實機畫面以兩版 OpenCV 離線比較，均辨識 Stage 1/3、Attack=True；不公開原始截圖。Windows／Linux CI 及兩平台單場完整戰鬥已通過，保留候選 lockfile；如日後發現無法合理解決的相容性問題，重新評估版本並保留漏洞 TODO。

### 實機與遠端驗收（2026-11-29，PR #19 程式版本 4088953）

- Windows／MuMu：一場完成、7 回合、0 敗北，任務約 358 秒，設定回復道具 0，正常達到停止條件並回到 idle。
- Linux／Xperia XZ3：一場完成、4 回合、0 敗北，任務約 140 秒，設定回復道具 0，正常達到停止條件並回到 idle。由直向桌面切換橫向遊戲後曾發生畫面幾何變更及裁切，重新連線後正常；自動比例與電源管理仍列 TODO。
- 維護者回報非 Tailnet 行動網路無法存取控制台；此為人工驗收，未獨立重現，亦未取代 Tailnet 內未獲專屬 capability 裝置的負向驗收。
- 獨立 AGY 審查（gemini-4-neon-high）分段完成主要 Headless、Tailscale、裝置、啟動、依賴與核心路徑；修正任務結束競態、非 JSON 截圖錯誤保留舊畫面、停止次數空白誤判為 0，補審通過。舊選配 GUI Web 橋接另被判定 BLOCK（裝置接管／截圖競態、快取時效、事件同步及座標 rounding）。本版封閉其 GUI 啟動、直接 startup 與全部 HTTP 路由（410），保留原始碼及重新啟用前的 TODO；不宣稱橋接內部問題已修復。原桌面 GUI、Headless 與 Tailscale 路徑保留。

### 合併後強化與驗收（2026-11-29）

- 已部署 PR #19 合併版本的 Windows／Linux 控制台及閘道，使用 OpenCV 4.11.0.86；兩端 HTTPS 正向及缺少 API 標記的 403 檢查通過。
- Linux 閘道的真實 Tailnet 負向驗收：保持 TCP 9443 網路許可，暫時排除測試裝置的應用 capability，從 Windows 透過 IPv4 取得 200 → 403（remote_access_denied）→ 200；已還原並核對原政策，SSH 與其他服務規則不變。IPv6 基準 DNS 未解析，未視為實測通過。Windows 閘道的實際未授權裝置驗收仍待執行。
- CI 安裝工具另納入掃描：uv 0.7.17 命中 9 筆 OSV 公告（可能重複指向同一漏洞）；改為 uv 0.13.10，Windows／Linux 官方 wheel 雜湊驗證通過，使用原 `uv.lock` 重新建立環境，Windows 57 項 Python、9 項 Node 及 Linux 49 項 Python 測試通過。
- CI Actions 鎖定完整 commit SHA，checkout 不保留認證、維持 contents: read；舊 Python 3.9 打包及 Gitee 強制鏡像 workflow 封存於 `docs/legacy-workflows/`，不再納入執行範圍，不應直接恢復使用。
- 私人電子郵件曾出現在公開 commit metadata；新提交使用 GitHub noreply，未重寫既有公開歷史。

掃描不涵蓋原生系統函式庫、未鎖定工具、所有間接二進位組件與未知漏洞。

## 合併門檻

- 公開差異與提交歷史須通過隱私／密鑰檢查。
- Windows 與 Linux CI 通過；獨立審查重大問題處理完畢。
- 舊 Web 路徑已停用；OpenCV 風險仍須處置或明確接受，方可正式發行；不得將 Draft PR 當成安全認證。
- 其餘待驗收項目參見 README 及平台驗收文件。