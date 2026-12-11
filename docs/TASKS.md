# StudyTrack 任務與驗收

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
- [x] 擁有者建立 Google OAuth Client、同意畫面、Calendar API 與 Render／本機 Redirect URI。
- [x] 本機 Access：真實 Google 帳號登入與日曆新增／修改／刪除端到端驗收，詳見 CALENDAR_LIVE_VALIDATION.md。公開 Render 流程仍待固定隧道。

## 部署與外部阻礙

- [x] 使用者確認 My Workspace，新服務限定 Singapore、free，既有服務不修改。
- [x] Gateway 模式與離線錯誤處理，禁止 Render 臨時 SQLite backend。
- [x] 程式已推送 wuguanyou/StudyTrack，新的 Render Web Service 已達 live，公開網址可開啟。
- [x] 無網域 Quick Tunnel 已接通，直接未授權 API 為 403；Render BACKEND_URL 已設定並部署，Google 回呼使用 Render。
- [ ] Cloudflare 固定隧道：需要可管理網域；目前使用會變動網址的免費 Quick Tunnel。
- [x] Render 公開站 Google 登入、待辦／讀書紀錄 CRUD 與真實 Google Calendar 同步驗收，重新整理後資料保存。
- [ ] 使用者另外一台實體裝置登入驗收（跨客戶端保存已有自動測試）。
- [x] 依擁有者要求保留原版首頁、九頁導覽；新增 Google 身分白名單管理員唯讀歷史資料入口，暫不綁定舊學生。
- [ ] Windows 常駐啟動與實際備份／還原演練。

## 測試證據

`python -m pytest tests -q`：25 passed（19 項後端／日曆、2 項 Gateway、2 項管理員歷史權限、2 項管理員學生操作），包含 Windows SQLite／Access 雙後端 API 測試及 Calendar mock 測試。`node --check static/app.js` 通過。原始五表匯入兩種引擎均完成；Access 讀取時 Decimal 與 seed 字串數值型別差異以正規化處理。

本機測試伺服器改為允許瀏覽器連線後，已完成九頁載入、課程加選、待辦新增／完成／編輯、讀書紀錄新增並連結待辦、週目標修改、個人 SQL 報表、重新整理與 API 重啟後保存、一分鐘計時器完成並儲存等實機驗證。測試資料位於獨立 Access 驗收檔，未加入公開 repository；瀏覽器 console 未出現 JavaScript error。公開站初期顯示後端尚未設定；同日晚間已接通 Quick Tunnel，並完成 Google 登入、待辦與讀書紀錄 CRUD、重新整理保存、真實 Calendar 新增／修改／刪除驗收。

## 管理員九頁操作

- [x] 頂部學生選單跨九頁共用；每個分頁與請求明確指定目標，不改變帳號綁定。
- [x] 管理員可加退選、設定學生週目標、待辦與讀書紀錄 CRUD，使用個別學生計時器／月曆／分析／獎勵／SQL 報表。
- [x] 一般帳號禁止指定其他學生；寫入仍驗證 CSRF、Origin 與修課關聯。
- [x] 同步工作依目標學生帳號歸屬，未綁定歷史學生不使用管理員日曆；Google 授權仍由本人處理。
