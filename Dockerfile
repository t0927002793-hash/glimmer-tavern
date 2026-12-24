# 單一容器版：Next.js（對外 $PORT）＋ FastAPI（僅限容器內 127.0.0.1:8000）
# 供 Render 免費方案使用；本機四服務架構仍由 docker-compose.yml 與各自的 Dockerfile 負責。

# --- 階段 1：建置前端 ---
FROM node:22-bookworm-slim AS web
WORKDIR /build
ENV NEXT_TELEMETRY_DISABLED=1 NEXT_OUTPUT=standalone
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY apps/web/ ./
RUN npm run build

# --- 階段 2：執行環境 ---
# 兩個階段都用 bookworm，直接複製 node 執行檔時系統函式庫才會相容
FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 \
    TZ=Asia/Taipei GLIMMER_ROOT=/srv PORT=10000
WORKDIR /srv

COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY apps/api/requirements.txt apps/api/requirements.txt
RUN pip install --no-cache-dir -r apps/api/requirements.txt && node --version

COPY apps/api/app apps/api/app
COPY supabase supabase
COPY start-render.sh render-proxy.mjs ./
COPY --from=web /build/.next/standalone apps/web
COPY --from=web /build/.next/static apps/web/.next/static
COPY --from=web /build/public apps/web/public

RUN useradd --system --no-create-home glimmer \
    && mkdir -p data static/audio static/qr \
    && chown -R glimmer data static apps/web/.next
USER glimmer

EXPOSE 10000
CMD ["bash", "/srv/start-render.sh"]
