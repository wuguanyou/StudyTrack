# StudyTrack 最終架構定案

定案日期：2026-12-11（Asia/Taipei）。本文件為後續開發與期末交付的依據。

## 產品定位

保留原版美術風格及總覽、我的待辦、讀書紀錄、提醒、獎勵、月曆、數據分析、SQL 實驗室、資料庫設計九頁。讓原有操作真正讀寫 Access，並將「學生個人登入及查看自己資料」列為新增功能；Google 登入與 Google Calendar 為新增整合。網站名稱維持 StudyTrack。

## 系統架構

```mermaid
flowchart TB
    Admin[管理員：選擇學生並管理原九頁] --> Site[瀏覽器中的 StudyTrack]
    Student[學生：登入並管理自己的資料] --> Site
    Site -->|HTTPS| Render["Render Singapore 免費服務<br/>提供前端與 API Gateway"]
    Render -->|HTTPS 加 Backend Token| Tunnel[Cloudflare Tunnel]
    Tunnel --> API["你的 Windows 電腦<br/>Python REST API"]
    API --> DB[(同一份本機 Access)]
    API <-->|本人登入與獨立日曆授權| Google[Google OAuth / Calendar API]
```

本機展示時，瀏覽器可直接連本機 Python API；公開展示透過 Render 與隧道轉送至同一個後端。

## 資料庫位置與分組

正式資料統一保存於你電腦上的同一份 `.accdb`，登入資料也在你的電腦。使用原五表並新增輔助表，不另維護一份正式登入資料庫，避免帳號與學習資料脫節。

| 分組 | Access 資料表 | 用途 |
| --- | --- | --- |
| 原有學習資料 | CourseTable、StudentTable、EnrollTable、TaskTable、StudyLogTable | 課程、學生、修課、待辦與讀書紀錄，保留既有資料與關聯 |
| 新增登入功能 | AccountTable、SessionTable、RateLimit | 帳號對應學生、密碼雜湊／Google 身分、伺服器 Session、登入限流 |
| 新增日曆功能 | CalendarConnection、CalendarSync | 加密授權 Token、個人日曆、事件 ID、持久同步佇列與重試 |

SQLite 僅保留為開發測試環境。Render 免費服務不保存正式資料庫；瀏覽器不再保存一份獨立學習資料庫。重新整理、換裝置或重啟 API，都由同一份 Access 取得資料。

## 登入與角色

| 身分 | 資料範圍與操作 |
| --- | --- |
| 管理員 | 登入後於上方「操作學生」選擇同學，在原九頁新增、修改、刪除待辦／讀書紀錄、加退選、調整週目標，查看個別學生月曆、獎勵、分析與 SQL 報表；保留全班歷史彙整 |
| 一般學生 | 以密碼或 Google 登入，只能讀寫本人資料，沒有切換其他學生的權限 |

管理員由本機擁有者明確授權，沒有預設共用密碼。公開服務可使用已驗證 Google 身分；解壓交付包後也可自行註冊本機密碼帳號，再由擁有者用 CLI 授予管理員權限，不依賴 Google 金鑰即可展示原有功能。

首次登入建立個人帳號。要接回原學生資料，必須由管理員核對後綁定，不以公開學號或同名自動認領。擁有者目前選擇不綁定自己的歷史學生資料；管理員仍可切換並管理原有資料。

每次請求都驗證登入身分、管理員權限、目標學生與修課關聯。管理員選擇保存在各分頁，請求帶 `X-StudyTrack-Student`，不修改帳號的 RecStd 綁定；寫入仍驗證 CSRF 與 Origin。有未儲存的計時或正在編輯時，先完成／重設才能切換學生。

## 日曆同步規則

登入與 Calendar 授權分開，未授權仍可操作所有學習功能。管理員替學生修改資料時，工作歸屬該學生自己的已綁定帳號，使用其本人授權的日曆；未綁定帳號的歷史學生先保存 Access，日後本人授權時補同步。不會同步到管理員自己的 Google Calendar。

Google 金鑰與加密金鑰保存在本機私人設定，Token 加密保存在 Access。Render 只需轉送用 Backend Token，不需保存 Google Secret。截止提醒維持提前 24 小時，建立／修改／刪除維持 Event ID 對應及錯誤重試。

## 交付與運作邊界

交付 ZIP 包含程式、說明及 Access 的一致性副本。先解壓，再由後端讀寫包內的 `data/StudyTrack.accdb`；壓縮檔不是可直接寫入的資料庫。副本移除真人帳號驗證資料、Session、Google Token 與同步工作，再用 Access 壓縮修復建立新檔，保留五張學習資料表。

目前實際工作庫保存在開發機 `data/StudyTrack-production-v2.accdb`；交付庫是可獨立執行的副本，兩者之後不會自動互相合併。含學生資料的 ZIP 僅供授權交付，不提交公開 GitHub。公開 repository 保存程式及空白設定範本。

公開站依賴你的電腦、API 與 Tunnel 持續運作；關機或休眠時暫時不能讀寫，Access 資料仍保留。目前無網域，使用免費 Quick Tunnel；重啟隧道需更新 Render BACKEND_URL，Google 回呼網址維持 Render。若日後有可管理網域，改為固定 Named Tunnel，整體架構不變。

後續以本架構為準，不重做九頁或另行搬移正式資料來源。細節見 [原版功能對照](ORIGINAL_FEATURES.md)、[API](API.md)、[操作手冊](OPERATIONS.md) 與 [Access 交付](ACCESS_DELIVERY.md)。
