#!/usr/bin/env bash
# 單一容器啟動腳本：同時執行 FastAPI（8000）、Next.js（3000）與原生 HTTP+WebSocket 代理（$PORT）。
# 對外代理必須等 FastAPI（含資料庫初始化）與 Next.js 都就緒後才開門，避免休眠喚醒瞬間搶跑回 502。
# 任一行程結束就讓整個容器以錯誤碼退出，由 Render 自動重啟，避免只剩一半服務還活著。
set -uo pipefail

root="${GLIMMER_ROOT:-/srv}"
stopping=0

stop_all() {
  stopping=1
  kill $(jobs -p) 2>/dev/null
}
trap stop_all TERM INT

# 背景子行程結束後會先變成 zombie，kill -0 仍會成功；一併看 /proc 狀態才抓得到啟動期崩潰。
proc_alive() {
  local pid="$1"
  kill -0 "$pid" 2>/dev/null || return 1
  local stat rest state
  stat=$(cat "/proc/$pid/stat" 2>/dev/null) || return 1
  rest="${stat##*) }"
  state="${rest%% *}"
  [ "$state" != "Z" ] && [ "$state" != "X" ]
}

# 映像是 python:3.12-slim-bookworm，沒有安裝 curl，改用 Python 標準庫探測。
api_ready() {
  python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2)" >/dev/null 2>&1
}

web_ready() {
  python -c "
import urllib.request, urllib.error
try:
    urllib.request.urlopen('http://127.0.0.1:3000/', timeout=2)
except urllib.error.HTTPError as e:
    raise SystemExit(0 if e.code < 500 else 1)
except Exception:
    raise SystemExit(1)
" >/dev/null 2>&1
}

# 限流與語音生成鎖存於行程記憶體，必須維持單一 worker
python -m uvicorn app.main:app --app-dir "$root/apps/api" \
  --host 127.0.0.1 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips 127.0.0.1 &
API_PID=$!

# 前端行程不需要金鑰，啟動前先移除（改綁 127.0.0.1:3000，由 render-proxy 統一對外含 WebSocket）
env -u OPENAI_API_KEY -u GEMINI_API_KEY -u ELEVENLABS_API_KEY -u ADMIN_PASSWORD -u JWT_SECRET -u DATABASE_URL \
  -u NEWEBPAY_HASH_KEY -u NEWEBPAY_HASH_IV -u TWQR_IMAGE_DATA_URL \
  HOSTNAME=127.0.0.1 PORT=3000 \
  node --max-old-space-size=192 "$root/apps/web/server.js" &
WEB_PID=$!

ready=0
started_epoch=$(python -c "import time; print(time.time())")
deadline_epoch=$(python -c "import time; print(time.time() + 60)")

while python -c "import time, sys; sys.exit(0 if time.time() <= float('$deadline_epoch') else 1)"; do
  if ! proc_alive "$API_PID"; then
    echo "[start-render] FastAPI (pid $API_PID) crashed during startup; stopping Next.js and exiting" >&2
    kill "$WEB_PID" 2>/dev/null || true
    wait 2>/dev/null || true
    exit 1
  fi
  if ! proc_alive "$WEB_PID"; then
    echo "[start-render] Next.js (pid $WEB_PID) crashed during startup; stopping FastAPI and exiting" >&2
    kill "$API_PID" 2>/dev/null || true
    wait 2>/dev/null || true
    exit 1
  fi
  if api_ready && web_ready; then
    ready=1
    break
  fi
  sleep 0.5
done

if [ "$ready" -ne 1 ]; then
  echo "[start-render] FastAPI and Next.js were not ready within 60s; not opening render-proxy" >&2
  stop_all
  wait 2>/dev/null || true
  exit 1
fi

elapsed=$(python -c "import time; print(f'{time.time() - float(\"$started_epoch\"):.1f}')")
echo "[start-render] FastAPI & Next.js ready in ${elapsed}s — starting render-proxy on :${PORT:-10000}"

# 原生 HTTP + Full-Duplex WebSocket 入口代理（對外 $PORT），確認上游就緒後才啟動
env -u OPENAI_API_KEY -u GEMINI_API_KEY -u ELEVENLABS_API_KEY -u ADMIN_PASSWORD -u JWT_SECRET -u DATABASE_URL \
  -u NEWEBPAY_HASH_KEY -u NEWEBPAY_HASH_IV -u TWQR_IMAGE_DATA_URL \
  PORT="${PORT:-10000}" \
  node --max-old-space-size=64 "$root/render-proxy.mjs" &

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
