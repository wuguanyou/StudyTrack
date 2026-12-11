# StudyTrack 期末報告補充說明

本文件補充原 15 頁期末報告，保留原檔供比對，不覆寫組員版本。

最終定位採「原九頁＋新增學生登入＋單一本機 Access」，詳見 [最終架構定案](FINAL_ARCHITECTURE.md)。登入與學習資料皆保存在擁有者電腦的同一份 Access；Render 僅提供網站與轉送。

## 可直接加入報告的更新內容

**功能定位**：原有九頁與 Access 學習資料庫為主體；學生個人登入列為新增功能。管理員維持原版切換學生的操作方式，可在九頁直接管理資料；一般學生登入後僅操作自己。交付 ZIP 解壓後，Python 後端讀寫其中指定的同一份 Access，並非將正式資料改存瀏覽器或 Render 臨時磁碟。交付副本與私人 OAuth 設定的處理方式詳見 [Access 交付說明](ACCESS_DELIVERY.md)。

**研究動機延續**：StudyTrack 持續處理「截止資訊分散、容易遺忘、不清楚學習時間分配」三個問題。目前將原本單一瀏覽器展示提升為具備個人帳號、REST API 與持久資料的應用。

**整體功能**：維持總覽、我的待辦、讀書紀錄、提醒、獎勵、月曆、數據分析、SQL 實驗室及資料庫設計九頁。加強課程搜尋加退選、待辦及讀書紀錄完整 CRUD、週目標設定、計時與個人化分析。排行榜以自願暱稱公開，私人資料不進入全班查詢。

**資料庫設計**：原五張資料表與 6,180 筆原始紀錄保留在本機新資料庫。新增 AccountTable、SessionTable、CalendarConnection、CalendarSync 與 RateLimit。Access 經 pyodbc／SQLAlchemy 實際測試；SQLite 保留為可獨立使用的開發環境。原始 RecStd 不會被登入者任意指定。

**資料完整性**：主外鍵與唯一限制涵蓋學生、課程、修課與帳號關係。分鐘、專注度、列舉狀態與完成時間受到限制。Access 對複合外鍵空值與 SQLite 的行為不同，因此新增 TaskEnrollID_FK 輔助欄位配合 DAO ValidationRule，保證讀書紀錄只能連結相同修課的待辦。

**登入與安全**：Google OAuth 2.0／OpenID Connect 與 Calendar 授權分離。OIDC 使用已驗證 sub 建立帳號；另外提供密碼雜湊登入。Session 存在伺服器且會輪替，Cookie 設 HttpOnly／SameSite，寫入請求驗證 CSRF 與 Origin。前端不持有 Google Secret、Refresh Token 或 Backend Token。

**日曆整合**：授權後建立使用者自己的 StudyTrack 日曆。待辦依截止日期建立事件並提前 24 小時提醒；讀書紀錄依開始時刻與分鐘同步。每筆工作保存 Event ID、同步版本、錯誤與重試狀態。先將資料與工作共同提交，再呼叫 Google，外部 API 故障不影響學習資料保存。

**部署架構**：Render Singapore 免費服務作為前端與 API Gateway；本機 Windows API 透過 Cloudflare Tunnel 連接持久化 Access。禁止使用 Render 免費暫存磁碟保存正式 SQLite。電腦離線時會影響服務可用性，但不刪除本機資料。正式維運需固定 Named Tunnel、Windows 常駐與私人備份。

## 驗收結果與限制

自動測試共 25 項通過（19 項後端／日曆、2 項 Gateway、2 項管理員歷史權限與 2 項管理員學生操作），涵蓋 SQLite／真實 Access CRUD、不同帳號隔離、Session／CSRF、跨客戶端登入、資料保存、FK／數值限制，以及 Calendar HTTP 模擬成功與失敗路徑。

擁有者已完成 Google Cloud、OAuth Client、測試使用者與日曆授權。本機 Access 環境已通過真實 Google 登入，以及待辦與讀書紀錄的日曆新增、修改、刪除驗收；修改沿用 Event ID，未產生重複事件。Google 已保存待辦提前 1,440 分鐘的 popup 提醒，尚未等待實際通知觸發。詳見 [實際驗收紀錄](CALENDAR_LIVE_VALIDATION.md)。Cloudflare Quick Tunnel 初期回覆 HTTP 429，晚間已成功建立；Render 更新 BACKEND_URL 並部署後已可轉送本機受保護 API，Google 回呼仍指向 Render。真實公開站登入、CRUD、重新整理保存與 Calendar 同步均已通過，另一台實體裝置驗收尚待完成；固定隧道則仍需要可管理網域。

擁有者選擇暫不綁定歷史學生資料，改用已驗證 Google 身分的管理員角色，可在原九頁切換學生、直接管理課程關聯與學習紀錄，並保留全班歷史分析彙整。普通帳號仍各自隔離；網站品牌與導覽維持 StudyTrack。

## 建議展示流程

1. 不同帳號登入並檢查資料隔離。
2. 搜尋課程、加選、建立待辦、記錄讀書、修改與刪除。
3. 重新整理、另一個裝置登入、重啟本機 API，確認資料仍存在。
4. 展示主外鍵、專注度 9 被拒絕、不同修課待辦不能連結。
5. 完成 Google 授權後，展示日曆建立、修改、刪除與提前提醒。
6. 暫停日曆連線，展示網站仍可保存資料，以及同步恢復後重試。

架構圖及 ERD 參見 [ARCHITECTURE.md](ARCHITECTURE.md)，實際操作與阻礙參見 [OPERATIONS.md](OPERATIONS.md)。
