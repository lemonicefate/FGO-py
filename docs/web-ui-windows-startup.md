# Windows 登入自動啟動（#15）

使用 fgoStartLocal.py 啟動本機控制台與選用的 Tailnet 閘道，不啟動 MuMu、
不自動連接裝置、不開始刷關、不消耗遊戲資源，不強制停止任何現有程序。

## 啟動方式

從已安裝的 Python 3 環境執行：
```powershell
python fgoStartLocal.py --console-dir "<headless FGO-py 工作目錄>" --config "<tailnet.local.json 的完整路徑>"
```

若僅檢查已存在服務，加上 --check-only。啟動器以專屬鎖避免同時執行；
若 Port 已有預期服務則跳過，若不是預期服務則停止並報錯。
啟動失敗不強制終止程序、不搶占 Port、不變更 Tailscale 或防火牆。
子程序的啟動記錄在 %LOCALAPPDATA%/FGO-py/startup/。
本機設定的 enabled=false 不會停止已運行的閘道；需依遠端設定說明手動關閉。

Windows 工作排程器新增 FGO-Web-Console-Logon：
- 目前使用者登入時觸發（非系統啟動前）。
- Interactive / Limited，無管理員提升，不保存密碼。
- 多重執行 IgnoreNew。使用現有 Python 直啟，不需要變更 PowerShell execution policy。
- 保留既有 FGO-Auto-P0-DryRun（Disabled），不修改其他任務。
- 取消自動啟動可在工作排程器停用這一個新任務，不會停止既有服務。

## 目前驗收

- 56 Python、5 Node 回歸測試通過；新增 4 項啟動器測試。
- 實際執行 check-only 和普通啟動器，兩個服務 PID 未變。
- 新排程 Ready、Interactive/Limited、觸發器 Enabled；手動觸發回傳
  LastTaskResult=0，PID 未變。此驗收僅證明已有服務時的冪等性。
- 真正登出/重新登入或 Windows 重開機後的冷啟動尚未驗收；
  必須確認兩個服務仍正常、9443 可用、沒有自動刷關。
  MuMu 是否需另行啟動及手動連線，另行確認。
- 不修改其他系統服務或電腦電源狀態。

## 回復

停用 FGO-Web-Console-Logon 即可取消未來登入觸發。
本機及遠端入口的停止方式請參考 web-ui-tailnet-access.md。
