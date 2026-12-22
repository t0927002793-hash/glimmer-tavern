#!/usr/bin/env bash
# 單一容器啟動腳本：同時執行 FastAPI 與 Next.js。
# 任一行程結束就讓整個容器以錯誤碼退出，由 Render 自動重啟，避免只剩一半服務還活著。
set -uo pipefail

root="${GLIMMER_ROOT:-/srv}"
stopping=0

stop_all() {
  stopping=1
  kill $(jobs -p) 2>/dev/null
}
trap stop_all TERM INT

# 限流與語音生成鎖存於行程記憶體，必須維持單一 worker
python -m uvicorn app.main:app --app-dir "$root/apps/api" \
  --host 127.0.0.1 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips 127.0.0.1 &

# 前端行程不需要金鑰，啟動前先移除
env -u OPENAI_API_KEY -u ADMIN_PASSWORD -u JWT_SECRET -u DATABASE_URL \
  -u NEWEBPAY_HASH_KEY -u NEWEBPAY_HASH_IV -u TWQR_IMAGE_DATA_URL \
  HOSTNAME=0.0.0.0 PORT="${PORT:-10000}" \
  node --max-old-space-size=192 "$root/apps/web/server.js" &

wait -n
code=$?

if [ "$stopping" -eq 1 ]; then
  wait
  exit 0
fi

echo "[start-render] 有服務意外結束（代碼 $code），關閉容器等待重啟" >&2
stop_all
wait
exit 1
