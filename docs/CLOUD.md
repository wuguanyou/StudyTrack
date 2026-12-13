# StudyTrack 獨立雲端版

雲端版使用原版九頁 HTML、CSS 與互動方式，新增的簡單帳號入口維持原位。Render Singapore 免費 Python Web Service 執行 `python cloud/server.py`，Neon Singapore 免費 PostgreSQL 持久儲存資料。家中主機、Access 驅動與 Cloudflare 隧道均不是雲端版的執行依賴。

本機 Access 版與原有備援保留，兩個版本的資料各自獨立。匯入保留五張原表的主鍵與既有資料，以及帳號和 Google 身分連結；Session 不轉移，日曆授權與事件對應不複製，避免兩個站台更新同一組事件。雲端需重新登入與授權日曆。不要自動把 Google 帳號綁定到歷史學生。

```mermaid
flowchart LR
  Browser[瀏覽器：原版九頁] --> Render[Render Singapore Python API]
  Render --> Neon[Neon Singapore PostgreSQL]
  Render --> Google[Google OIDC / Calendar]
  Local[本機 Access 版] --> Access[原有 accdb]
```

```mermaid
erDiagram
  StudentTable ||--o{ EnrollTable : 修課
  CourseTable ||--o{ EnrollTable : 課程
  EnrollTable ||--o{ TaskTable : 待辦
  EnrollTable ||--o{ StudyLogTable : 讀書紀錄
  TaskTable o|--o{ StudyLogTable : 可選關聯
  StudentTable ||--o| AccountTable : 個人帳號
  AccountTable o|--o{ SessionTable : 登入狀態
  AccountTable ||--o| GoogleConnection : 日曆授權
  AccountTable ||--o{ CalendarSync : 同步佇列
```

## 執行與安全

建置：`pip install -r cloud/requirements.txt`。環境變數：`DATABASE_URL`（TLS PostgreSQL）、`PUBLIC_URL`、`SECRET_KEY`、`TOKEN_ENCRYPTION_KEY`、`GOOGLE_CLIENT_ID`、`GOOGLE_CLIENT_SECRET`。只在私人設定及 Render 環境變數保存真實值，禁止提交資料庫匯出、帳號資料、密碼或金鑰。

網站以提供的 B 版為介面基準，取消額外的 HTTP Basic 網站入口帳密。首頁與靜態資源直接開啟，沿用右上角登入視窗註冊或登入。除 Session 與登入註冊外，所有資料 API 都要求個人 Session；未登入的 SQL 查詢也會拒絕。查詢、寫入、月曆與分析僅使用登入者自己的資料，不能切換到其他學生。原有歷史資料仍完整保留，但不自動開放或綁定。所有個人帳號操作受 Session、CSRF、擁有者檢查與 RowVersion 防止覆蓋保護。Session 與 OAuth Cookie 在 HTTPS 下設定 Secure、HttpOnly、SameSite=Lax。

PostgreSQL 保存全部正式資料與 CalendarSync outbox。原版報表的 SQLite 僅為記憶體中、限制為五張表且依帳號隔離的唯讀查詢暫存；SQLite 不是雲端永久資料庫。寫入使用參數化 SQL，經後端驗證後直接寫入 PostgreSQL。`cloud_database.py` 僅轉換受信任的後端 Access 查詢語法（TOP、InStr、DateAdd、IDENTITY），不接受任意瀏覽器 SQL。

Google 登入回呼為 `${PUBLIC_URL}/auth/google/callback`；日曆回呼為 `${PUBLIC_URL}/auth/calendar/callback`，須另外加入 Google Cloud 既有網頁 OAuth 用戶端。日曆保留持久化 outbox、事件 ID、更新版本、Token 加密與失效處理。免費 Web Service 休眠時背景重試會暫停，下次喚醒再處理；已同步到 Google 的事件提醒仍由 Google 處理。

`GET /health` 僅回報服務及儲存類型，不提供學生資料或憑證。免費方案有用量與休眠限制；不使用 Render 臨時檔案儲存正式資料，不自動購買付費資源。主鍵、外鍵、唯一值、欄位驗證與原有資料表結構在 PostgreSQL 中重新建立；原始 Access 檔案不修改。

## 目前驗證狀態

個人帳號不會自動取得其他學生的修課。待辦、讀書紀錄與計時器的課程欄旁提供「搜尋／加選課程」，直接開啟既有帳號視窗搜尋課名或教師。尚未修課時選單顯示提示並停用新增／計時；加選成功後立即刷新三處選單，並選取剛加選的課程，不需重新登入。

已在實際 Neon PostgreSQL 測試帳號註冊、課程搜尋與加選、待辦和讀書紀錄 CRUD、帳號資料隔離、CSRF、舊 RowVersion 拒絕及新連線的提交資料讀取。匯入的六張表已逐欄與私人 Access 快照核對一致。公開 Render 網址另驗證無額外帳密視窗、未登入拒絕資料讀寫、註冊、加選與待辦新增修改刪除，測試資料均清除。原版 CSS 及九頁導覽內容核對相同。

依擁有者選擇，Google 的兩個新雲端回呼暫不儲存，Google 登入和日曆授權入口維持顯示。現階段新站的 Google 流程會因回呼尚未登記而失敗；一般帳密登入及原版資料操作可使用。日曆真實同步須在擁有者完成回呼與授權後另行驗收，不能將既有的模擬測試視為真實同步完成。
