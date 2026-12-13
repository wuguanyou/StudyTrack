# StudyTrack

**保留原九頁介面，提供本機 Access 版與獨立 PostgreSQL 雲端版。** 雲端版不依賴家中電腦開機；兩個版本的資料分開保存，後續修改不會自動合併。詳見 [獨立雲端版](docs/CLOUD.md) 與 [本機架構](docs/FINAL_ARCHITECTURE.md)。

保留原有九頁與 Access 資料庫；學生個人登入及 Google Calendar 整合為新增功能。管理員可在九頁上方切換學生並直接管理資料。未來交付 ZIP 解壓後，後端讀寫其中指定的同一份 Access；見 [Access 交付說明](docs/ACCESS_DELIVERY.md)。

家中主機備援入口：[StudyTrack](https://studytrack-v2-wuguanyou.onrender.com/)（入口密碼保護、自動登記臨時隧道；主機須開機連網）。獨立雲端版使用另一個服務與 Neon PostgreSQL，不覆蓋此備援。

獨立雲端入口：[StudyTrack 雲端版](https://studytrack-wuguanyou.onrender.com/)。以 B 版介面為基準，九頁導覽保留，不需額外的瀏覽器帳密；登入後只能查看與修改自己的資料。課程、學生、修課、待辦、讀書紀錄及帳號已匯入並核對，歷史資料不對外公開。Google 登入與日曆授權入口保留；新雲端網址的 OAuth 回呼暫未核准儲存，因此 Google 功能尚待完成該設定。一般帳密登入及資料操作已通過雲端測試。

第 6 組學生學習與待辦管理系統。保留原始 Liquid Glass 美術、淺色／深色與九個功能頁面，改用 Python REST API、個人帳號、伺服器端 Session 及持久化資料庫。

## 本機啟動

需要 Python 3.12+。Access 模式需要 Windows、相同位元的 Access Database Engine ODBC 驅動與 DAO。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe scripts/secrets_setup.py
./scripts/start-local.ps1 -Python .venv/Scripts/python.exe
```

開啟 http://127.0.0.1:8000 。建立帳號後，先在總覽搜尋、加選課程。密碼至少 12 個字元，以 scrypt 雜湊。註冊不會取得任何既有學生的資料。Email 密碼帳號目前未加入寄信驗證與忘記密碼；Google 帳號以已驗證的 OIDC `sub` 識別，避免僅依 Email 自動合併。

`.env` 僅保存在本機，啟動腳本將它載入程序環境。正式部署直接設定環境變數。不可提交 `.env`、Access、SQLite、原始學生資料、Google Token 或備份。

## 資料庫與原始資料

原始五張表保留：CourseTable、StudentTable、EnrollTable、TaskTable、StudyLogTable。新增帳號、Session、CalendarConnection、CalendarSync 與登入限流表。新安裝只匯入 5,071 門課程目錄；私人資料透過以下命令匯入新的本機資料庫。

```powershell
# 目標必須是新檔案，原始檔不會被修改。
python scripts/migrate_legacy.py C:/private/original.accdb --sqlite data/studytrack.sqlite3
python scripts/migrate_access.py data/StudyTrack-production.accdb --source C:/private/original.accdb
```

本開發機若要先使用本機介面，可執行 `./scripts/start-local.ps1 -Python ../.venv-win/Scripts/python.exe -LocalOnly`；加 `-SQLite` 可切回 SQLite 測試。一般 clone 請使用自己建立的 `.venv/Scripts/python.exe`。

SQLite 預設保存於 `data/studytrack.sqlite3`。Access 模式在 `.env` 設定 `ACCESS_DATABASE_PATH` 的絕對路徑。Access 與 SQLite 可分別啟動測試，切換不會自動合併兩邊後續修改。資料庫格式及日期會正規化，保留原始五表所有既有紀錄。可用 `python scripts/verify_data.py <原始.accdb> <目標.accdb或sqlite3>` 逐筆驗證，輸出僅含筆數，不列印私人資料。Access 的可空複合外鍵以新增 `TaskEnrollID_FK` 輔助欄位實作；驗證規則要求它與紀錄的修課一致，未關聯待辦時兩個欄位皆為空。

既有學生資料保留但不自動讓新帳號認領，避免輸入學號即可取得他人的私人資料。若需要將歷史紀錄交給真實帳號，管理員必須先確認身分，再用 `scripts/link_legacy.py` 明確綁定；網站沒有任意切換學生功能。

## 功能

九頁包括總覽、我的待辦、讀書紀錄、提醒、獎勵、月曆、數據分析、SQL 實驗室、資料庫設計。課程搜尋／加退選、待辦與讀書紀錄完整 CRUD、每週目標、計時器、個人分析、徽章、點數與自願暱稱排行榜都有實際資料操作。退選保留歷史紀錄。刪除待辦保留讀書紀錄並清除連結。

SQL 實驗室執行後端定義的具名 SQL 報表，僅查詢登入者資料。舊版 `/api/sql` 已移除。瀏覽器不再送任意 SQL 或學生身分。

擁有者可使用原 Google 帳號的頂部「操作學生」選單，在原有九頁切換學生並新增、修改、刪除課程關聯、待辦及讀書紀錄，設定週目標並查看月曆、分析與排行榜。另保留全班歷史總覽。一般帳號仍只管理自己的資料。此功能不會自動綁定歷史學生，也不會同步其他學生資料到管理員日曆。詳見 [原版功能保留對照](docs/ORIGINAL_FEATURES.md) 與操作手冊。

## Google 登入與日曆

先完成 [Google Cloud 操作與阻礙](docs/OPERATIONS.md)。登入僅要求 `openid email profile`；使用者另按日曆授權才要求 StudyTrack 自建日曆權限與日曆清單讀取。不同意授權仍可使用網站。

日曆授權後，建立個人 StudyTrack 學習日曆並補同步既有待辦／讀書紀錄。待辦事件以截止時刻建立，設定 1,440 分鐘前 popup 提醒；讀書事件以實際開始時刻及分鐘數設定。CRUD 在同一資料庫交易中寫入 CalendarSync，保存 Event ID、版本、狀態、錯誤與重試次數。背景程序每 30 秒處理，網路失敗指數退避；Refresh Token 經 Fernet 加密，授權撤銷時要求重新授權。

日曆錯誤不會讓學習資料遺失。停止同步刪除本機授權資料，Google 既有日曆與事件仍保留。若同時刪除 Google 端整個日曆，需管理員清除 CalendarID 後重新授權；不要把一般權限錯誤解讀為允許刪除其他日曆。

## 部署架構

Render 使用 Singapore 免費 Web Service，執行 `pip install -r requirements.txt`、`HOST=0.0.0.0 python app.py`。`APP_MODE=gateway` 時 Render 只提供前端與 API 轉送，資料實際保存在 Windows 本機 Access，經 Cloudflare Tunnel 連接。所有轉送皆附獨立 Backend Token，本機 API 必須設定 `REQUIRE_BACKEND_TOKEN=1`。

Render 不儲存正式 SQLite。程式會拒絕在 Render 以 SQLite backend 模式啟動。也可透過持久化 PostgreSQL 的 `DATABASE_URL` 單獨部署 backend，需自行提供資料庫；本專案不自動購買服務、不建立會到期的免費資料庫作永久資料庫。

Quick Tunnel 僅供驗證，主機名每次重啟都會改變，無 uptime 保證。正式運作要由擁有者登入 Cloudflare 建立 Named Tunnel、固定 hostname，並讓 Windows API／Tunnel 隨系統啟動。電腦關機或休眠時 API 無法使用，但 Access 資料仍保留。詳見 [操作手冊](docs/OPERATIONS.md)。

沒有網域時，可先以 `scripts/start-local.ps1 -Port 8001` 啟動受 Backend Token 保護的 API（不要加 `-LocalOnly`），再執行 `scripts/start-quick-tunnel.ps1 -Port 8001`。將產生的臨時網址更新至 Render BACKEND_URL 並部署；Google 回呼仍維持 Render 網址。詳見操作手冊的無網域流程。

## 測試與文件

```powershell
python -m pytest tests -q
node --check static/app.js
```

Windows 測試同時覆蓋 SQLite 與實際 Access ODBC；其他平台覆蓋 SQLite。Calendar HTTP 測試使用 mock 驗證新增／更新／刪除、刷新、撤銷與重試，不能取代擁有者 Google Cloud 設定完成後的真實日曆驗收。

- [任務與驗收狀態](docs/TASKS.md)
- [系統架構與資料庫關聯圖](docs/ARCHITECTURE.md)
- [REST API](docs/API.md)
- [Google、Cloudflare 與部署操作](docs/OPERATIONS.md)
- [期末報告補充說明](docs/FINAL_REPORT_V2.md)

原始參考為組員網站、Group6 原始 ZIP、StudyTrack_Render.zip 與 15 頁期末報告。所有私人原始檔保留於開發機，未提交至本公開儲存庫。
