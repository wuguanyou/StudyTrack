# Access 交付與新增功能定位

原有九個功能頁保留為系統主體；學生個人登入、Google 登入與 Calendar 整合列為新增功能。管理員可在原頁面切換學生並新增、修改、刪除學習資料，一般學生登入後只操作自己的資料。

## ZIP 與真正寫入的資料庫

ZIP 是交付容器，執行前必須完整解壓。後端實際開啟解壓目錄內的 `.accdb`，所有課程關聯、待辦、讀書紀錄與週目標都寫入這同一個檔案；新增帳號、Session 與日曆同步工作亦保存於同一份 Access。程式不直接修改 ZIP 內壓縮的資料庫。

建議交付目錄：

```text
StudyTrack/
  app.py
  models.py
  admin_history.py
  calendar_sync.py
  requirements.txt
  static/
  scripts/
  docs/
  data/StudyTrack.accdb
  .env.example
```

解壓後私下建立 `.env`，把 `ACCESS_DATABASE_PATH` 指向解壓後 `data/StudyTrack.accdb` 的實際路徑。使用 `scripts/start-local.ps1` 啟動時會先切到專案目錄，因此也可設定 `ACCESS_DATABASE_PATH=data/StudyTrack.accdb`。須有相符架構的 Access ODBC 驅動及 Python 相依套件。`DATABASE_URL` 只供明確切換到 SQLite 的開發測試，不代表另有一份正式資料。

目前開發機使用 `data/StudyTrack-production-v2.accdb`；將來製作交付包時，以停止 API 後的一致性副本放入交付目錄，不覆寫原始 Group6 資料庫。檔名可以調整，必須與解壓後的設定一致。

## 交付副本與私人設定

含原學生資料的 ZIP 僅供授權的專題交付，不提交公開 GitHub。公開 repository 保留程式、課程目錄與設定範本，排除 Access、私人資料與金鑰。

正式打包前應從副本移除真人帳號的 Session、Google Token、Calendar 連線與同步工作、登入限流及真人帳號驗證資料，保留原有五張學習資料表與必要空白新表。不要直接交出目前已登入且已授權的工作資料庫。保留在自己電腦運作的原庫不做上述清除。

`.env`、Google OAuth JSON、Client Secret、Backend Token、加密金鑰與管理員身分白名單不放入 ZIP。接收者使用自己的私人設定；Google 登入及日曆需另外設定 OAuth Client 和回呼網址。首次登入的新帳號不會自動認領歷史學生，管理員資格由擁有者私下授予。

交付 ZIP 已在本機建立，尚未對外上傳。先閱讀包內 START_HERE.md；可以不設定 Google 金鑰，先建立本機密碼帳號，由本機擁有者透過 grant_history_access.py --local-account --confirm 明確授予管理員權限，再展示原有九頁。若之後提供另一份 Access，應先比對資料表、關聯、欄位與原始筆數，再決定匯入或升級，不直接覆蓋現有資料。

交付流程以已停止 API 時取得的一致性備份為來源，只修改新副本。移除真實帳號、Session、Google 連線／Token、同步與限流資料後，用 Access CompactDatabase 產生全新檔案，避免刪除資料留在未使用頁面。五張學習資料表逐筆比對不變，驗收結果寫入包內 DELIVERY_VALIDATION.json。
