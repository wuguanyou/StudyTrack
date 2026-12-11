# 系統架構與資料庫關聯

產品範圍與部署決策以 [最終架構定案](FINAL_ARCHITECTURE.md) 為準；本頁補充資料表關聯與實作限制。

```mermaid
flowchart LR
    Browser[瀏覽器：九頁介面] -->|HTTPS / REST / HttpOnly Cookie| Render[Render Singapore Free：Flask Gateway]
    Render -->|HTTPS + X-Backend-Token| Tunnel[Cloudflare Tunnel：目前 Quick Tunnel，固定部署改 Named Tunnel]
    Tunnel --> API[Windows Python / Waitress API]
    API -->|SQLAlchemy / pyodbc| Access[(本機持久化 Access)]
    API -.開發環境可切換.-> SQLite[(磁碟 SQLite)]
    API -->|OIDC 身分驗證| OIDC[Google Identity]
    API --> Outbox[CalendarSync 持久佇列]
    Outbox -->|每 30 秒 / 加密 Token / 重試| Calendar[Google Calendar API]
```

Render 與本機使用相同程式，APP_MODE 選擇 gateway 或 backend。Gateway 不開啟資料庫，不保存 Token；只將指定 HTTP 方法、Cookie、JSON 與 CSRF Header 轉送至預先設定的 HTTPS 網址。所有 `/api` 和 `/auth` 本機入口驗證 Backend Token，公開 health endpoint 不含私人資料。前端不會取得 Backend Token、Google Client Secret 或 Refresh Token。

```mermaid
erDiagram
    AccountTable ||--|| StudentTable : owns
    StudentTable ||--o{ EnrollTable : enrolls
    CourseTable ||--o{ EnrollTable : offers
    EnrollTable ||--o{ TaskTable : contains
    EnrollTable ||--o{ StudyLogTable : records
    TaskTable |o--o{ StudyLogTable : optional_same_enrollment
    AccountTable ||--o{ SessionTable : authenticates
    AccountTable ||--o| CalendarConnection : authorizes
    AccountTable ||--o{ CalendarSync : queues
    StudentTable {
      int RecStd PK
      string StudentID UK
      string StudentName
      float ReadingGoals
    }
    CourseTable {
      int CourseCode PK
      string CourseNumber
      string CourseName
      string Teacher
    }
    EnrollTable {
      int EnrollID PK
      int RecStd_FK FK
      int CourseCode_FK FK
      string EnrollStatus
    }
    TaskTable {
      int TaskID PK
      int EnrollID_FK FK
      string ExpirationDate
      string CompletionStatus
      string DoneDate
    }
    StudyLogTable {
      int LogID PK
      int EnrollID_FK FK
      int TaskID_FK FK
      int TaskEnrollID_FK FK
      string StudyDate
      int Minutes
      int FocusScore
    }
    AccountTable {
      int AccountID PK
      int RecStd_FK FK
      string Email UK
      string GoogleSub UK
      text PasswordHash
    }
    SessionTable {
      string SessionHash PK
      int AccountID_FK FK
      string CsrfToken
      float ExpiresAt
    }
    CalendarConnection {
      int AccountID_FK PK
      string CalendarID
      text TokenCiphertext
      string Status
    }
    CalendarSync {
      int SyncID PK
      int AccountID_FK FK
      string EntityType
      int EntityID
      string EventID
      int Revision
      string State
    }
```

## 邊界與完整性

- Session Cookie 使用 256 位隨機值，資料庫僅保存 SHA-256 摘要。登入與登出輪替 Session，最長 7 天，匿名 CSRF Session 1 小時。
- 修改 API 驗證 CSRF Token 與存在時的 Origin。OAuth 使用 Authlib 驗證 state、nonce、簽章、issuer、audience 與 PKCE。
- 所有私人查詢由 AccountID → RecStd → EnrollID 授權。未授權物件回覆 404。
- 管理員歷史資料另以本機 ADMIN_GOOGLE_SUBS 白名單授權已驗證的 Google 身分，或由本機擁有者明確授予 ADMIN_ACCOUNT_IDS 以支援離線展示，歷史彙整僅 GET；九頁操作以 X-StudyTrack-Student 明確指定目標，可管理其學習資料，不修改登入者 RecStd。CalendarSync 使用目標學生的 AccountID；未綁定帳號則不建立同步工作。一般帳號不可使用此入口。
- StudentID、GoogleSub、Email、帳號對學生關係、學生對課程修課關係有唯一限制；PK／FK 由資料庫實際執行。
- Minutes 1–1440，FocusScore 1–5，ReadingGoals 大於 0 至 168。API 拒絕小數分鐘、錯誤列舉、空白標題與未來讀書日期；資料庫保留 CHECK 或 Access DAO ValidationRule。
- 讀書紀錄連結待辦時，以 `(TaskID_FK, TaskEnrollID_FK)` 複合外鍵參照 `(TaskID, EnrollID_FK)`，另驗證 TaskEnrollID_FK 等於紀錄的 EnrollID_FK。這解決 Access 不能接受只有一側為空的複合外鍵問題。
- 學習資料與日曆工作在同一交易寫入。外部 API 成功後以 Revision 條件更新，避免舊工作覆蓋較新修改；Event ID 不因一般修改變動。
- 單一本機 API 程序執行一個 Calendar worker。Access 適合課堂小規模使用；高併發情境應改用持久化 PostgreSQL。

所有日期以台灣時區顯示，資料庫保存 ISO 8601 本地時刻，傳 Google 時加 `+08:00`。讀書紀錄時間是實際開始時刻，不以同步當下時間取代。
