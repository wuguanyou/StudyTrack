# REST API

回覆 JSON。錯誤格式 `{"error":"說明"}`；400 格式不符、401 未登入、403 CSRF／Origin／Gateway 驗證失敗、404 無權存取或不存在、409 資料完整性、429 登入限流、503 後端離線。

先 GET `/api/session` 取得 Cookie 與 `csrf`。所有 POST／PATCH／DELETE 都要附 `X-CSRF-Token`。一般帳號不可指定其他學生。已授權管理員可加 `X-StudyTrack-Student: <RecStd>`，同一組學習 API 會針對指定學生讀寫；每次請求重新驗證權限，不修改 Session 身分。

| 方法與路徑 | 功能 |
| --- | --- |
| GET /api/health | 版本、執行模式與是否設定儲存連線 |
| GET /api/config | 是否設定 Google 登入 |
| GET /api/session | 取得 CSRF 與登入狀態 |
| POST /api/auth/register | name、email、password；建立學生與帳號 |
| POST /api/auth/login | email、password；輪替 Session |
| POST /api/auth/logout | 撤銷 Session |
| GET/PATCH /api/me | 個人姓名、系所、ReadingGoals、Alias、LeaderboardOptIn |
| GET /api/courses?q=&page=1 | 依課名／教師／課號搜尋，每頁 30 筆 |
| GET/POST /api/enrollments | 我的修課；POST CourseCode 加選／重新加選 |
| DELETE /api/enrollments/:id | 退選，保留資料 |
| GET/POST /api/tasks | 我的待辦清單／新增 |
| GET/PATCH/DELETE /api/tasks/:id | 讀取／修改／刪除自己的待辦 |
| GET/POST /api/logs | 我的讀書紀錄清單／新增 |
| GET/PATCH/DELETE /api/logs/:id | 讀取／修改／刪除自己的讀書紀錄 |
| GET /api/reports/due | 登入者未完成待辦及實際 SQL |
| GET /api/reports/hours | 登入者各修課讀書分鐘及 SQL |
| GET /api/reports/focus | 登入者各讀書方式平均專注度及 SQL |
| GET /api/leaderboard | 自願參加的暱稱、點數與自己標記，不含學生 ID／Email |
| GET /api/calendar/status | 授權狀態、待處理／錯誤數 |
| POST /api/calendar/retry | 將未完成工作提前重試 |
| DELETE /api/calendar/connection | 移除本機日曆授權，停止同步 |
| GET /auth/google | Google OIDC 登入 |
| GET /auth/google/callback | OIDC 回呼 |
| GET /auth/calendar | 已登入者獨立授權日曆 |
| GET /auth/calendar/callback | 日曆回呼，檢查原登入帳號 |

新增待辦必要欄位：EnrollID_FK、TaskTitle、ExpirationDate。可填 Content、TaskType、CompletionStatus、Priority、EstHours；完成時由伺服器管理 DoneDate。

新增讀書紀錄必要欄位：EnrollID_FK、Minutes。可填 TaskID_FK、StudyDate、StudyMethod、FocusScore、ReadingContent、Reflections。TaskEnrollID_FK 由伺服器管理，不允許客戶端改寫。

所有 PATCH 只更新指定欄位並重新驗證整筆資料。退選課程可維護歷史紀錄，但不得新增待辦或讀書紀錄；先重新加選即可新增。
# 管理員歷史資料

`GET /api/admin/history`：只允許已列入本機 `ADMIN_GOOGLE_SUBS` 的已驗證 Google 帳號，回傳原匯入學生、修課、待辦、讀書紀錄、統計筆數與實際讀取 SQL。僅含歷史學習資料，不含帳號密碼、Session、Google Token。未登入為 401、非管理員為 403；不接受寫入。不更改個人學生綁定或建立日曆同步工作。

## 管理員九頁學生操作

`GET /api/admin/students` 回傳學生編號、姓名與學號，僅管理員可用。上方「操作學生」選擇後，`/api/me`、修課、待辦、讀書紀錄、報表與日曆狀態 API 使用 `X-StudyTrack-Student` 的目標。`/api/me` 回傳 ActorRecStd、ManagedStudent、CanManageStudents；管理其他學生只能修改姓名、系所及週目標，不能更改其登入資料或公開排行榜設定。普通帳號偽造目標 Header 為 403；找不到學生為 404。寫入仍需 CSRF 與 Origin 驗證。

CalendarSync 以目標學生綁定的 AccountID 寫入；未綁定帳號的歷史學生直接保存在 Access，日後本人授權時補同步。不會使用管理員的 Calendar。Google 授權、撤銷與重試仍由帳號本人進行。
