# 跨平台安裝（uv / Python 3.11）

## 支援範圍

Windows x86-64 與 Linux x86-64，共用 `pyproject.toml` 和 `uv.lock`。
預設為 Headless Web UI；Qt GUI 與舊版網關探索各是選配。
舊 requirements.txt、Windows Portable 安裝及正在運行的程序保持原樣。
不需要 Docker，不會自動連接 Android 或開始刷關。

## 第一次安裝

先依 [uv 官方安裝說明](https://docs.astral.sh/uv/getting-started/installation/) 安裝 uv，
並確認 `uv --version` 可執行。本次 lockfile 使用 uv 0.7.17 產生及測試。
uv 管理 Python 3.11 及專案 .venv，不需要更換系統 Python。

Windows：解壓縮專案，執行 install.bat；成功後雙擊 start.bat。
Linux（Debian 13 x86-64）：若未安裝原生圖形相依或 ADB，先由管理員執行：

```sh
sudo apt install libgl1 libglib2.0-0t64 adb
```

之後以一般使用者在專案目錄執行：

```sh
sh install.sh
sh start.sh
```

以瀏覽器開啟 http://127.0.0.1:15000/。
實體手機需啟用 USB 偵錯、本人確認 RSA 授權；Linux USB 權限依發行版配置。
MuMu 或其他模擬器的 ADB 連線須先按原本操作方式完成。
預設不對其他電腦暴露控制台；遠端 Tailscale 為選配，
參考 web-ui-tailnet-access.md（需自己的裝置、網域、授權設定）。

原版 Qt GUI 選配：

```text
install.bat --gui
sh install.sh --gui
```

選配 GUI 後，從 FGO-py 目錄以該專案 .venv 的 Python 執行 fgoGui.py。
Linux GUI 的顯示環境與原生 Qt/X11 函式庫需另外驗證。
舊版 /gw 網關探索須額外 `--legacy-gateway`，Linux 可能需 C 編譯器。
一般 Headless UI 掃描 ADB 裝置不依賴此選配。

## 更新、回復

先停止 FGO-py 控制台（不是只暫停刷關）。
建議下載新的 Release/checkout 至新目錄，保留原版以便回復；
按需備份自己的 fgoConfig.json、Teamup 配置及本機 Tailnet 設定，
不要將這些資料公開。新版目錄執行 install.bat 或 sh install.sh。
update.bat / update.sh 只依當前版本的 uv.lock 同步套件，不自行 git pull、
不覆寫設定、不啟動遊戲。若使用 GUI，更新時仍須加 --gui。
安裝器使用現有 controller lease 防止在同使用者的控制台運作時更新。
啟動腳本直接使用 .venv，沒有隱含套件更新。

## 維護及已知限制

- Python 固定 3.11 系列；Airtest 1.3.2、pponnxcr 2.1、NumPy 1.26.3、PuLP 2.7.0，保留已驗證主版本。ONNX Runtime Windows 保留 1.16.3，Linux 使用 1.23.2；Debian 13/glibc 2.41 實測舊版 wheel 因 executable stack 匯入失敗，新版通過。未降低系統安全限制。
- Airtest 的 setup metadata 在 Windows 加入 pywin32，且不分平台宣告 pywinauto。
  uv 靜態 metadata 將二者限定 Windows；Linux Android 路徑不使用 Windows 自動化。
  Airtest 安裝後的 upstream metadata 仍可能讓 pip check 回報缺 pywinauto，
  這是已知上游 metadata 不一致，不代表 Windows-only 模組應裝在 Linux。
- Airtest 與 pponnxcr 分別宣告 opencv-contrib-python 和 opencv-python。
  兩者都提供 cv2，官方不建議混裝；此版為保持現有相依相容，
  兩者固定 4.6.0.66（Windows 實測 cv2 4.6.0），不是長期理想方案。
  不要獨立更新或卸載其中一個；環境損壞時建立全新的 .venv。
  後續需處理上游依賴，才能真正只保留一個 OpenCV 發行套件。
- Debian 系統原本缺 libGL；原生 apt 套件與 Python 虛擬環境是不同層級。
  不由安裝腳本自動執行 sudo。
- 不會自動安裝 uv、不會要求系統管理員密碼。Android 連線與遊戲資源消耗
  必須由操作者自行確認。

## 測試

```text
uv sync --locked --python 3.11
uv run --no-sync python scripts/check_headless.py
node --test tests/test_headless_browser.cjs
```

Qt GUI 回歸測試需先加裝 --extra gui，再執行 check_headless.py --gui。
GitHub Actions headless-ci.yml 以 Windows / Ubuntu 24.04 矩陣執行上述測試，
不連接真實 Android 裝置。實機測試、USB 授權及刷關驗收另外紀錄。

## 本次驗收紀錄（#18）

- 最終跨平台 uv.lock 解析 73 個套件；Windows Python 3.11.7、Linux uv-managed Python 3.11.13。
- Windows 獨立 .venv：Headless 44 項、加裝 Qt 後全部 57 項 Python、7 項 Node 測試通過。Headless pip check 通過。最終 lock 的 Windows GUI dry-run 無變更。start.bat --help 及 install.bat --help 通過；現有控制器存在時 update.bat 正確拒絕（exit 1）。未替換原運行環境。
- Linux Debian 13：獨立 .venv 安裝 52 個套件，無 pywin32。使用從 Debian 官方套件下載、僅於 staging 解壓的 libGL/GLX/GLdispatch，透過測試程序專用 LD_LIBRARY_PATH 執行；44 項 Python Headless 測試通過。核心匯入 cv2 4.6.0、ONNX Runtime 1.23.2、NumPy 1.26.3、pponnxcr、Airtest 成功。pip check 僅出現已知 Airtest 要求 pywinauto 的一項不一致。install.sh、update.sh 實際執行成功；start.sh 冷啟動 HTTP 200、disconnected/running=false、無 marker 403，測試程序已停止。未安裝全域原生函式庫、未修改系統 DNS 或其他服務、未連接手機。
- 正式 Linux 部署仍須由管理員安裝原生 libGL 及 ADB；不把 staging LD_LIBRARY_PATH 設為永久設定。實體手機連線、遊戲及 Windows 全新冷啟動仍待驗收。GitHub Actions 已寫好但未推送或在 GitHub 執行。
