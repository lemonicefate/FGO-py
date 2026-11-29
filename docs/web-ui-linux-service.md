# Linux 使用者常駐服務

適用於已完成 uv / Python 3.11 安裝、原生 libGL 與 ADB 安裝的 Linux。
以一般使用者執行，不需 root，不會自動連接手機或啟動刷關。
控制台只監聽 127.0.0.1:15000。不要將原始 HTTP 端口直接暴露於網路。
遠端入口應沿用具應用程式授權檢查的 Tailscale 閘道。

## 設定 systemd

在專案根目錄，建立 ~/.config/systemd/user/fgo-web-console.service。
將以下兩個 /absolute/path/to/project 替換為實際專案絕對路徑：

```ini
[Unit]
Description=FGO-py local Web Console (no automatic gameplay)
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
Type=simple
WorkingDirectory=/absolute/path/to/project/FGO-py
ExecStart=/absolute/path/to/project/.venv/bin/python -u /absolute/path/to/project/FGO-py/fgoHeadless.py --port 15000
Environment=PATH=/usr/local/bin:/usr/bin:/bin
Environment=NO_COLOR=1
Environment=MPLBACKEND=Agg
UMask=0077
NoNewPrivileges=true
Restart=on-failure
RestartSec=5
TimeoutStopSec=15

[Install]
WantedBy=default.target
```

```sh
systemd-analyze --user verify ~/.config/systemd/user/fgo-web-console.service
systemctl --user daemon-reload
systemctl --user enable --now fgo-web-console.service
systemctl --user status fgo-web-console.service
```

如需開機後不登入也啟動，先確認 loginctl show-user "$USER" -p Linger；
若尚未啟用，由管理員依需求設定 linger。不要停止其他服務或使用 root 執行 FGO-py。

停止及取消自動啟動：systemctl --user disable --now fgo-web-console.service。
更新前先停止服務，以免 controller lease 拒絕更新。請先完成或停止遊戲任務。

## 實機驗收（#17）

- Android 10 / Xperia XZ3 H9493，ADB USB 已授權。
- 官方 MyCard 版 2.117.0（com.komoe.fgomycard）已安裝，操作者確認登入原帳號。舊 Play 版已不存在。兩種台服套件均映射 TW。
- Web API connect 200、idle、manualReady=true。第一次截圖遇 409，方向初始化後重試連續 4/4 成功。JPEG 1280×720 live，首張 2237 ms，後續 634/624/600 ms。服務端實測 live 截圖 200；未對外傳輸截圖。
- 實際 render 2880×1440、左右裁切各 160px、scale 0.5；畫面非空白，映射角點及中心皆在有效畫面範圍。尚未驗證實際觸控。
- 繁中 OCR 合成圖原始字串辨識為 123·，既有 ocrInt 正確解析 123；實際畫面偵測 20 個非空文字區域（1503 ms）。不等於全部文字或戰鬥 stage 判斷已驗收。
- systemd --user verify、enable --now 通過；現場 Linger=yes，ActiveState=active、UnitFileState=enabled、NRestarts=0。只監聽 127.0.0.1:15000。真實重新開機尚未驗收。
- 實際服務 connect / screenshot / disconnect 200，無效 frame ID 409、無效座標 400、缺 API marker 403。未發送有效觸控、未開始刷關。遠端 Tailscale 入口已另行部署（見下節）。

## 16:9 實機戰鬥驗收（2026-11-29）

原生 18:9 畫面出現 Stage OCR 無法辨識。依上游方案停止遊戲、將邏輯解析度調為 1440×2560（直向）、重新啟動遊戲及控制台。實際橫向截圖為 2560×1440；離線辨識讀到 Stage 1/3，Attack 按鈕辨識成功。操作者確認 iPhone 遠端操作及完整一場自動戰鬥順利完成。此為手動裝置設定，不代表自動適配或自動喚醒已實作。真實重開機、未授權裝置及其他關卡情境仍待驗收。

## Linux 遠端入口驗收

另建 fgo-tailnet-gateway.service 使用者服務，Requires/After=fgo-web-console.service，僅監聽 127.0.0.1:15002，已啟用、運作中。管理員執行 `sudo tailscale serve --bg --https=9443 --accept-app-caps=github.com/lemonicefate/FGO-py/cap/control http://127.0.0.1:15002`。新增單一 Linux 主機 IPv4/IPv6、tcp:9443、src=*、專用 capability control=true 的 Grant；既有 Windows FGO、SSH、備份與 legacy 規則保持不變。不啟用 Funnel，不改永久 operator 權限。

2026-11-29 Windows 獨立 Tailnet peer 以有效 TLS 憑證、正確 SNI/Host 實測 Linux：首頁 200（含追蹤參數也 200）、status 200、devices 200（1 台 XZ3）、缺 marker 403、非預期 query 400、跨來源 POST 403。Ego Lite 真實瀏覽器載入控制台成功。兩個 Linux 服務均 active/enabled，NRestarts=0；Serve/Funnel status 明確 tailnet only。MyCard 不在前景，因此未連接或送出觸控。此階段尚未完成 iPhone 實機操作；其後的 16:9 實機戰鬥驗收見上節。非 Tailnet 外部負向連線及真實重開機仍待完成。

撤回遠端入口：先 `sudo tailscale serve --https=9443 off`，再移除僅 Linux 的 FGO Grant，視需要 `systemctl --user disable --now fgo-tailnet-gateway.service`；不得 reset Serve 或修改其他 Grant。
