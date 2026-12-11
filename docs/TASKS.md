# StudyTrack v2.0 任務與驗收

更新日期：2026-12-11（Asia/Taipei）。勾選代表已有程式或測試證據，不表示尚待外部授權的整體流程已驗收。

## 原始檔與資料庫檢查

- [x] 檢查本機 v0.1、StudyTrack_Render.zip、原始 Group6 ZIP、15 頁期末報告。
- [x] 確認自己的 GitHub 原為空儲存庫；組員 repository 僅讀取，不修改。
- [x] 實際透過 Windows 64-bit pyodbc 連接原始 Access，核對五表筆數。
- [x] 在新的 SQLite／Access 檔案保留 5,071 課程、30 學生、152 修課、590 待辦、337 讀書紀錄。
- [x] 原始 ZIP、Access、學生 seed 與私密環境資料皆保留在本機，未列入公開 Git。

## 後端、帳號與九頁功能

- [x] Flask／Waitress REST API、Session 輪替、HttpOnly／SameSite Cookie、CSRF、Origin、登入限流。
- [x] Email 密碼註冊登入與 OIDC 程式、首次 Google 登入建立帳號、禁止任意切換學生。
- [x] 每次課程關聯、待辦、讀書紀錄、報表與日曆工作依帳號授權。
- [x] 課程搜尋／分頁／加退選、待辦 CRUD、讀書紀錄 CRUD、每週目標與個人設定。
- [x] 九頁、計時器、提醒、個人月曆、分析、徽章與自願暱稱排行榜。
- [x] 主外鍵、唯一與列舉、分鐘／專注度／完成時間、同課程待辦關聯的資料庫限制。
- [x] 重啟後與另一個登入客戶端取得同資料的自動測試。

## Google Calendar

- [x] 登入與日曆授權分離、個人日曆、Event ID、24 小時提醒與歷史資料補同步。
- [x] 待辦／紀錄 CRUD 同交易寫入持久同步佇列。
- [x] 加密 Token、Refresh Token 更新、撤銷後重新授權、退避與重試、版本競爭保護。
- [x] 模擬 HTTP 測試覆蓋建立／更新／刪除、失敗重試、Token 更新與撤銷。
- [ ] 擁有者建立 Google OAuth Client、同意畫面、Calendar API 與實際 Redirect URI。
- [ ] 真實 Google 帳號登入與日曆新增／修改／刪除端到端驗收。

## 部署與外部阻礙

- [x] 使用者確認 My Workspace，新服務限定 Singapore、free，既有服務不修改。
- [x] Gateway 模式與離線錯誤處理，禁止 Render 臨時 SQLite backend。
- [ ] Cloudflare 固定隧道：Quick Tunnel 兩次 HTTP 429，需要擁有者建立 Named Tunnel。
- [ ] 隧道接通後於 Render 設定 BACKEND_URL／BACKEND_TOKEN，再完成公開站跨裝置資料驗收。
- [ ] Windows 常駐啟動與實際備份／還原演練。

## 測試證據

`python -m pytest tests -q`：19 passed，包含 Windows SQLite／Access 雙後端 API 測試及 Calendar mock 測試。`node --check static/app.js` 通過。原始五表匯入兩種引擎均完成；Access 讀取時 Decimal 與 seed 字串數值型別差異以正規化處理。

本機 in-app browser 無法連線 127.0.0.1（ERR_CONNECTION_TIMED_OUT），因此不將本機逐頁瀏覽器操作列為已通過；須使用本機瀏覽器或接通固定隧道後完成實機驗收。
