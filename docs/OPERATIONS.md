# 操作手冊與待本人完成事項

## Google Cloud（需要擁有者登入）

1. 在 Google Cloud Console 建立專案，啟用 Google Calendar API。
2. 設定 OAuth 同意畫面、應用名稱、聯絡資訊、隱私政策與授權網域。測試模式加入實際驗收使用者；要長期使用請完成適用的發布／驗證步驟。Google 外部測試應用的部分 Refresh Token 有效期限較短，不能當永久授權。
3. 建立「網頁應用程式」OAuth Client。加入實際網站兩個精確 Redirect URI：`https://<網站>/auth/google/callback` 與 `https://<網站>/auth/calendar/callback`。本機驗證可另加 `http://127.0.0.1:8000` 的相同路徑。
4. Client ID 與 Secret 設定在本機 API 程序的 `GOOGLE_CLIENT_ID`／`GOOGLE_CLIENT_SECRET` 環境變數；不得貼到 README、公開 GitHub 或前端。
5. 重啟本機 API。先以 Google 登入，再於月曆頁獨立授權。每位使用者建立自己的日曆。
6. 建立待辦及讀書紀錄，等候同步；修改標題／時間後確認事件更新，再刪除並確認事件移除。檢查日曆頁待處理數為 0。撤銷 Google 授權後，確認 StudyTrack 仍能 CRUD，且提示重新授權。

正式 OAuth 必須有穩定 PUBLIC_URL、持續相同的 SECRET_KEY／TOKEN_ENCRYPTION_KEY。更換加密金鑰會使既有 Token 無法解密，需重新授權。切勿在瀏覽器、Render gateway 或 log 保存 Google Token。

參考：[Google OIDC](https://developers.google.com/identity/openid-connect/openid-connect)、[OAuth 網頁流程與 Token 更新](https://developers.google.com/identity/protocols/oauth2/web-server)、[Calendar events](https://developers.google.com/workspace/calendar/api/guides/create-events)。

## Cloudflare 固定隧道（需要擁有者登入與網域）

2026-12-11 初期 Quick Tunnel 兩次回覆 HTTP 429；晚間使用 cloudflared 2026.12.0 已成功建立。Render 的 BACKEND_URL 已更新並部署，公開 API 可透過隧道連到本機 Access。無網域可使用此免費臨時方案；不保證可用性，關閉或重啟後網址會改變。不能以此視為固定隧道已完成。

### 無網域的測試啟動方式

先在第一個 PowerShell 視窗啟動受保護的 API（不可加 `-LocalOnly`）：

```powershell
./scripts/start-local.ps1 -Python ../.venv-win/Scripts/python.exe -Port 8001
```

私人 `.env` 須維持 `APP_ENV=production`、`APP_MODE=backend`、`REQUIRE_BACKEND_TOKEN=1`、`PUBLIC_URL=https://studytrack-v2-wuguanyou.onrender.com`，以及現有 Access 路徑與金鑰。一般 clone 請使用自己的 Python venv 路徑。

第二個 PowerShell 視窗執行：

```powershell
./scripts/start-quick-tunnel.ps1 -Port 8001
```

腳本先確認未帶 Backend Token 的 API 請求會收到 403，再建立隧道。將印出的 `https://…trycloudflare.com` 設為自己 Render 服務的 BACKEND_URL，保留其餘環境變數並重新部署。不要直接公開以 `-LocalOnly` 啟動的開發 API。兩個視窗需保持執行，Windows 不可休眠。

Google OAuth 回呼網址維持 Render 的 `/auth/google/callback` 與 `/auth/calendar/callback`，不用隨臨時隧道網址變更。Google 金鑰與加密 Token 只留在本機後端。每次隧道重啟都需重新設定 Render BACKEND_URL；不需修改或上傳 Access 檔案。

讀取驗證：`python scripts/verify_public_gateway.py --public https://studytrack-v2-wuguanyou.onrender.com --tunnel <新的隧道HTTPS網址>`。此檢查涵蓋直接存取拒絕、Render API 轉送、Google 回呼網址；不能取代實際登入與 CRUD 驗收。

### 改為固定公開網址

需要可加入 Cloudflare 管理的自有網域，或由學校／組織管理者提供並設定的網域。現有 Render 的 onrender.com 網址不能當作自有 DNS zone 使用。本專案不代購網域或開通付費方案；沒有網域時先維持上述臨時測試流程。

1. 登入 Cloudflare Zero Trust，建立 Cloudflared Named Tunnel。
2. 將擁有者管理網域的一個 hostname 指向該 Tunnel；服務 URL 設為 `http://127.0.0.1:8000`。
3. 依 Cloudflare 顯示的 Windows 啟動命令啟動 connector。Tunnel Token 是秘密，使用私有環境變數／作業系統的秘密儲存機制，禁止提交 Git。
4. 本機 API 設定 `APP_MODE=backend`、`APP_ENV=production`、`REQUIRE_BACKEND_TOKEN=1`、`PUBLIC_URL=https://<Render網站>`、`ACCESS_DATABASE_PATH=<正式Access絕對路徑>`。設定隨機 `BACKEND_TOKEN`，至少 32 位元組。
5. Render gateway 設定 `APP_MODE=gateway`、`APP_ENV=production`、`BACKEND_URL=https://<固定hostname>`、相同 `BACKEND_TOKEN`、隨機 `SECRET_KEY`、`PUBLIC_URL=https://<Render網站>`、`HOST=0.0.0.0`。
6. 確認直接訪問隧道 `/api/session` 沒帶 Backend Token 時為 403；由 Render 網站登入時能正常存取。
7. 先確定功能正常，再用 Windows Task Scheduler 設定 API 與 connector 開機啟動，停用休眠。此步驟由擁有者確認本機的常駐政策。電腦離線時，Render 顯示服務離線訊息，資料仍在 Access。

參考：[Cloudflare Quick Tunnel 限制](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)。固定 Tunnel 也可搭配 Cloudflare Access Service Token 增加邊界保護，但須另行設定機器對機器認證，不能用互動登入頁擋住 Render 的 API 轉送。

## Render

本次建立的新服務：[studytrack-v2-wuguanyou](https://studytrack-v2-wuguanyou.onrender.com/)，[Dashboard](https://dashboard.render.com/web/srv-dcdpiclbedkc73a17le0)。已確認 Singapore／free。2026-12-11 晚間已透過 Quick Tunnel 接通本機受保護 API，驗證 `storage_configured=true`、Google 登入啟用與 Render 回呼網址正確。真實公開站登入與 CRUD 仍須依驗收紀錄確認。臨時隧道離線或重啟後，應重新檢查 BACKEND_URL 與服務狀態。

新建服務而非修改既有服務，來源只允許 `wuguanyou/StudyTrack`，地區 Singapore、plan free、branch main、build `pip install -r requirements.txt`、start `python app.py`。環境變數以 Dashboard 或已驗證的 MCP 設定。健康檢查可設 `/api/health`；回覆 status=ok 僅表示 gateway 程序可運作，storage_configured=false 表示尚未設定後端，不能視為完整系統驗收。

Render 免費磁碟非持久化，因此 gateway 模式不在 Render 存資料庫。程式阻止 Render backend 使用本機 SQLite。免費 Render 會閒置休眠，首次請求可能需等待喚醒。[Render 免費方案限制](https://render.com/docs/free)。本專案不建立付費資源或自行升級。

## 備份與還原

Access：停止 API 與 Access 桌面編輯，確認沒有 `.laccdb` 鎖定，再複製正式 `.accdb` 到私人備份目錄。SQLite：使用 SQLite backup API 或停止服務再複製資料庫，不能只複製運作中的主檔而忽略 WAL。備份也必須保護加密 Token 與 Secret；不要上傳公開 GitHub。

還原到新路徑，確認五表筆數、FK／驗證、Session／Calendar 資料後，修改環境變數切換。不要覆寫原始 Group6 資料庫。

## 歷史學生資料綁定

### 管理員在九頁切換與管理學生

依擁有者最新要求，保留原學生資料，不自動綁定。目前 Google 帳號可由管理員私下授予學生管理權限：

```powershell
python scripts/grant_history_access.py --email <已完成Google登入的擁有者Email> --confirm
```

腳本只將已驗證的 Google sub 加入本機私人 `.env` 的 `ADMIN_GOOGLE_SUBS`，不更改 AccountTable → StudentTable 的關係、不建立共用密碼、不輸出 Google 身分值。重啟 API 後，同一帳號可在頂部「操作學生」選擇學生，在原有九頁新增、修改、刪除待辦／讀書紀錄、加退選、設定週目標、使用計時器、月曆與 SQL 報表。選「我的帳號」回到本人資料。全班歷史總覽仍提供唯讀彙整。

彙整歷史 API 只接受 GET，以原匯入資料的非空 StudentID 判定歷史學生。伺服器檢查 Google sub 白名單，一般學生即使自行顯示按鈕也會收到 403。回傳不含帳號、密碼、Session 或 Google Token。切換操作學生不會重新綁定帳號。編輯資料時，只有目標學生已綁定帳號才寫入該學生的 CalendarSync，絕不排入管理員自己的日曆。每個分頁獨立保存選擇，每次請求帶目標學生 Header；有未完成的編輯或計時器時會阻止切換。

### 本人資料綁定（另外確認才執行）

管理員先私下核對使用者身分與原 RecStd。`python scripts/link_legacy.py --email <Email> --student <RecStd> --confirm` 只允許將尚無學習資料的新帳號綁定未被認領的舊學生。腳本不對網路開放、不依公開學號自動認領，會撤銷現有 Session。

## 不使用 Google 的本機交付展示

完整解壓交付 ZIP 後依 START_HERE.md 建立環境；setup_access_delivery.py 會產生新的私人金鑰並指定包內 Access，不包含任何既有帳號密碼或 Google Token。先在網站自行註冊密碼帳號，停止 API，由本機擁有者執行 `python scripts/grant_history_access.py --email <剛註冊的Email> --local-account --confirm`，再重啟 API，即可在九頁上方切換學生管理資料。此模式以明確的 AccountID 私人白名單授權，一般使用者不能自行升級角色。Google 功能仍可另外設定。
