# FGO-py Tailscale 遠端控制設定（#14）

## 目前模式：Tailnet 全裝置授權

本機 FGO 控制台維持 http://127.0.0.1:15000。
獨立閘道 fgoTailnet.py 只監聽 127.0.0.1:15002。
Tailscale Serve 在獨立 HTTPS 9443 轉送至閘道，並提供 FGO 專屬 App Capability。
不啟用 Funnel，不直接將原本無金鑰控制台暴露於 LAN，不覆蓋 443/8443。
Tailscale 節點須具備網路連通及 FGO 專屬 capability 才能操作。
現行全裝置授權涵蓋符合 Tailnet 政策的其他使用者及 tagged nodes；不是只有本人手機。
節點分享、路由與裝置狀態仍可能影響實際可達性。

## 本機設定檔

設定檔位於 FGO-py/tailnet.local.json（Git 忽略）；範本為 tailnet.example.json。
首次安裝請複製範本，填寫實際 Tailscale DNS 名稱，確認 enabled=true。

- enabled：僅在啟動時檢查；改為 false 不會自行停止已運行的服務。
- host：實際的 Tailscale HTTPS 主機名稱，含 :9443。
- https_port：9443，gateway_port：15002；此版固定專用 Port，防止意外覆蓋其他服務。
- access_mode：tailnet 或 policy，標記管理模式；實際裝置授權以 Tailscale Grants 為準。
- allowed_login：null 表示只檢查專屬 capability（可支援 tagged nodes）；指定確切登入名稱可額外限制使用者，需重啟閘道。
- funnel：必須為 false；不要改用 tailscale funnel。

本機程式不會自行修改雲端 ACL，僅編輯 access_mode 不會變更裝置白名單。

## 啟動與停止

從 FGO-py 目錄啟動現有 Web UI 後，再執行：
```powershell
python fgoTailnet.py --config tailnet.local.json
```

另開終端機確認 Tailscale Serve 狀態、原有服務配置後，必要時啟用專用入口：
```powershell
tailscale serve --bg --https=9443 --accept-app-caps=github.com/lemonicefate/FGO-py/cap/control http://127.0.0.1:15002
```

關閉遠端入口只執行：
```powershell
tailscale serve --https=9443 off
```
再正常關閉 fgoTailnet.py 閘道。不要執行 serve reset，會影響其他 Serve 服務。
Serve 背景設定與 Python 服務生命週期不同。已新增 Windows 使用者登入啟動器及排程，
參考 web-ui-windows-startup.md；真正重開機/登入後的冷啟動仍待驗收。

## 日後改為裝置白名單

到 https://login.tailscale.com/admin/acls 的 General access rules。
找到描述為 FGO remote console only - all Tailnet devices, HTTPS 9443 的新增規則。
只編輯這條 FGO grant，將 src 的 "*" 替換為授權裝置的 Tailscale IPv4/IPv6；
dst 保持 FGO 主機 IPv4/IPv6，ip 維持 tcp:9443，app 保持原專屬 capability：

```json
{
  "src": ["<approved-client-v4>", "<approved-client-v6>"],
  "dst": ["<FGO-host-v4>", "<FGO-host-v6>"],
  "ip": ["tcp:9443"],
  "app": {
    "github.com/lemonicefate/FGO-py/cap/control": [{"control": true}]
  }
}
```

這是範本，不要直接把占位符貼入正式政策。
更新並儲存後，以授權/未授權裝置實測。避免同時留著原本 src "*" 的 FGO grant，
因為 Grants 是累加式的。原有 legacy 全 Port 規則仍保留，但未取得 FGO
專屬 capability 的裝置會被閘道拒絕。裝置重新註冊後要重新確認 IP。
如只想限制使用者而不限制裝置，可另外設定 allowed_login；不要以裝置名稱字串冒充身分。
停用 FGO 授權時只移除這條新增 grant，並關閉 9443。

## 安全邊界與驗收

閘道拒絕缺少/錯誤 capability、非 loopback、錯誤 Host/Origin、缺少固定 API marker、
未列出的路徑、非 JSON POST；轉送目標固定 127.0.0.1:15000。原始本機控制台保持不變。
信任 Tailscale Serve 注入的 app capability；同主機的本機程序仍在信任邊界內，
不應把 15002 或 15000 轉送給其他代理。未公開本機設定、政策備份或遊戲截圖。

- 初版 51 Python + 5 Node regression 通過；全 Tailnet 模式新增 capability-only 測試後
  52 Python 通過。精確登入名稱模式仍可使用。
- ego lite 新增一條 All users and devices → FGO 主機兩個 Tailscale 地址 tcp:9443
  且帶專屬 capability 的規則；後台回報 1 grant has been added，原有兩條一般規則保留。
- 部署前 Serve 設定私下備份於 backup/fgo-serve-before-9443.json。
  重新讀回確認原本 443/8443 TCP 與 Web mappings 完全一致，Funnel 未啟用。
- 15002 僅 IPv4 loopback；無 capability 的直接 GET 根路徑 403。
- 真實 ego lite HTTPS 前端讀取 status HTTP 200、idle、manualReady；手動 JPEG
  成功解碼 1280x720，254552 bytes，209 ms；auto 預設 false；無 marker 的 API HTTP 403。
  此為家中 Windows 主機自身的 Tailscale HTTPS 實測，不代表手機/外部網路已驗收。
- 獨立 Linux 實體主機經 Tailscale IP 連線、維持原網域 SNI 和憑證驗證：首頁 200/86 ms，狀態 200/84 ms，JPEG 200/398 ms、257902 bytes、1280x720；無 marker 403。該主機 accept-dns=false，MagicDNS 已啟用但本機解析失敗，未修改其 DNS 設定。
- 手機點擊連結時出現 invalid_query，閘道日誌確認首頁附帶 utm_source。已修正：授權成功的 GET 首頁忽略且不轉送 query string，其他 API 原有限制不變。57 Python 測試通過；部署後實際 HTTPS 首頁附參數 200、status 附非預期參數 400、缺 marker 或本機缺 capability 403；原 headless PID 未變、MuMu idle。待手機重新驗收。
- 手機跨網路完整驗收、非 Tailnet 外部負向測試、真實重開機後自動啟動仍未驗證。
  未操作遊戲或消耗遊戲資源。

官方文件：
- https://tailscale.com/docs/features/tailscale-serve
- https://tailscale.com/docs/features/access-control/grants/grants-app-capabilities
- https://tailscale.com/docs/features/access-control/grants/grants-explained
