# Google Calendar 實際驗收

驗收日期：2026-12-11，Asia/Taipei。本機網站使用 Windows Access 正式工作檔，並以擁有者授權的 Google Calendar API 核對結果；不是模擬 API 測試。

| 操作 | 待辦 | 讀書紀錄 |
| --- | --- | --- |
| 新增 | 12/14 18:00 截止，Google 事件已建立 | 12/10 19:00–19:30，Google 事件已建立 |
| 修改 | 12/15 20:00 截止，標題更新 | 12/10 18:00–18:45，方式與內容更新 |
| Event ID | 修改前後相同 | 修改前後相同 |
| 刪除 | Access 資料移除，Google 事件取消 | Access 資料移除，Google 事件取消 |

Google 事件標題、說明、開始與結束時間皆與已保存同步工作一致；新增與修改階段均僅有兩筆作用中的驗收事件，刪除後為零。測試紀錄均標示「同步驗收」，完成後已清除，不修改原始學生紀錄。

待辦事件已核對 `useDefault=false` 且存在 `method=popup, minutes=1440`，修改截止日期後仍保留。這證明提前 24 小時提醒設定已存入 Google，尚未實際等待通知觸發；使用者裝置仍須允許日曆通知。

驗證腳本：`scripts/verify_calendar_live.py --email <已授權帳號> --phase created|updated|deleted`。依序在網站完成各階段操作並等待同步後執行。詳細 Event ID 與驗證狀態僅存在被 Git 排除的 `private/`，OAuth Secret 與 Token 不輸出、不提交。

## Render 公開站驗收

同日晚間 Quick Tunnel 已建立，Render BACKEND_URL 已設定並部署。未帶 Backend Token 直接訪問隧道 API 回覆 403；Render 可正常轉送，Google 回呼仍指向 Render。Google 登入透過既有授權成功回到自己的 Access 帳號。

從 Render 公開站新增驗收待辦（12/16 18:00 截止）與讀書紀錄（12/11 17:00–17:30），重新整理後資料仍存在。Google API 核對兩筆建立成功；從公開站修改為待辦 12/17 20:00、讀書 12/11 16:00–16:45，事件內容與 Access 一致、Event ID 不變、無重複事件，且待辦仍有 1,440 分鐘提醒。最後從公開站刪除兩筆資料，Access 紀錄移除、Google 事件取消、作用中的驗收事件為零。

此結果不代表固定網址隧道或另一台實體裝置已驗收。Quick Tunnel 網址會隨重啟變更，需更新 Render BACKEND_URL；Windows 與 API／connector 需保持運作。
