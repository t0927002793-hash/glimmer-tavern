# 微光酒館 Glimmer Tavern

AI 情感對話策略分析與數位內容服務。上傳聊天截圖，免費看前 30% 初探，付款後解鎖完整報告與 45 秒語音錦囊。

| 目錄 | 內容 |
|---|---|
| `apps/web` | Next.js 15 官網、`/app` 分析流程、`/admin` 付款審核 |
| `apps/api` | FastAPI：分析、金流、帳本、語音 |
| `supabase/migrations` | PostgreSQL 結構（SQLite 會自動建立） |
| `n8n-workflows` | 每晚 22:00 Threads 導流範本 |
| `apps/voice-worker` | 第二階段預留 |

## 三步啟動（Windows 本機）

需要 Node.js 22 以上與 Python 3.12。

1. **填設定**：將 `.env.example` 複製成 `.env` 並填寫。還沒有 OpenAI 金鑰時，可先設 `DEMO_MODE=true` 看完整流程。
2. **放收款碼**：啟動後到 `/admin` 上傳，或將圖片存成 `static/qr/fubon_twqr.png`。未設定時頁面會顯示佔位提示，不影響其他功能。
3. **啟動**：在專案根目錄執行，完成後開啟 <http://localhost:3000>。

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

修改 `.env` 後，按 Ctrl+C 停止再重新執行即可生效。

## 正式部署（Docker）

主機需安裝 Docker、開放 80 與 443，網域 A 記錄指向主機。

1. `.env` 設定 `DOMAIN=您的網域`、`NEXT_PUBLIC_SITE_URL=https://您的網域`、`JWT_SECRET`、`ADMIN_PASSWORD`，並確認 `DEMO_MODE=false`。
2. Linux 主機先執行 `mkdir -p data/n8n && sudo chown 1000:1000 data/n8n`，讓 n8n 能寫入資料。
3. 執行 `docker compose up -d --build`，再以 `docker compose ps` 確認 `api` 顯示 healthy。

修改 `.env` 後執行 `docker compose up -d` 重新套用。在本機用 Docker 測試時，`NEXT_PUBLIC_SITE_URL` 請填 `https://localhost`，瀏覽器會提示自簽憑證。

請定期備份 `data/`（訂單、帳本、付款截圖）與 `static/audio/`。

## 免費雲端部署（Render，月費 NT$0）

不需自有網域或主機。`render.yaml` 只建立一個免費服務 `glimmer-tavern`，單一容器同時執行 Next.js 與 FastAPI。

1. 將本儲存庫推上 GitHub 私有儲存庫（`.env` 與 `_dispatch/` 已被 `.gitignore` 排除）。
2. Render Dashboard → New → Blueprint → 連結該儲存庫並套用。
3. 到服務的 Environment 填寫 `ADMIN_PASSWORD` 與 `NEXT_PUBLIC_*` 賣家資訊，存檔重啟後立即生效，不需重新建置。
4. 開啟 `/admin` 上傳富邦收款碼。

運作方式：Next.js 監聽 Render 指定的 `$PORT`，並把 `/api/*` 與 `/static/*` 轉送到同容器的 FastAPI（`127.0.0.1:8000`）。任一程式結束，容器就會退出並由 Render 重啟。對外網址自動採用 Render 內建的 `RENDER_EXTERNAL_URL`，使用自有網域時再設定 `NEXT_PUBLIC_SITE_URL`。

注意事項：

- 免費服務閒置 15 分鐘會休眠，下次請求約需 1 分鐘喚醒。要避免休眠，可用 UptimeRobot 每 5 分鐘呼叫 `/api/health`。
- 每個工作區每月有 750 小時免費額度，只夠一個服務整月不休眠。
- 免費服務沒有永久硬碟，重新部署、重啟或休眠都會清空本機檔案。**正式收現前必須將 `DATABASE_URL` 改為 Supabase PostgreSQL**，否則訂單、帳本與後台上傳的收款碼都會消失。
- 付款截圖與語音檔即使改用 Supabase 仍存在暫存硬碟。語音可重新產生；付款請以富邦 App 的入帳紀錄為準。

## 金流切換

| 時機 | 設定 | 說明 |
|---|---|---|
| 12/23 藍新送審 | `PAYMENT_MODE=TWQR_AI`，填妥 `NEXT_PUBLIC_*` 賣家資訊 | 審核看的是官網、標價、四大條款與賣家資訊，網站必須能從外網開啟 |
| 12/24 搶先收現 | `PAYMENT_MODE=TWQR_AI`，填妥 `TWQR_*` 並放入收款碼 | 截圖驗單，疑慮案件到 `/admin` 核准 |
| 藍新測試 | `PAYMENT_MODE=BOTH`、`NEWEBPAY_ENV=sandbox` | 使用藍新測試商店的金鑰 |
| 藍新核准後 | `PAYMENT_MODE=NEWEBPAY` 或 `BOTH`、`NEWEBPAY_ENV=production` | 換成正式商店金鑰；`NEWEBPAY_PAYMENT_METHODS` 只填已核准的付款方式 |

藍新 `NotifyURL` 由程式自動帶入：`https://您的網域/api/v1/payments/newebpay/notify`。

## 匯入 n8n 流程

```bash
docker compose exec n8n n8n import:workflow --input=/workflows/threads_nightly_funnel.json
```

開啟 `https://您的網域/n8n/`，先通過 `.env` 設定的帳密，再建立 n8n 擁有者帳號。流程內需填寫網址與憑證；三個 Threads 節點預設停用，取得 Threads API 權限後再啟用。

## 測試

```powershell
cd apps\api; ..\..\.venv\Scripts\python.exe -m pytest
cd ..\web; npm run build; npm run lint
```

設定 `TEST_DATABASE_URL` 可改用**空的** PostgreSQL 測試資料庫執行同一套測試。請勿指向正式資料庫。
