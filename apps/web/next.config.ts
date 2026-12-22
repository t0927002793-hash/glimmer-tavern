import { existsSync } from "node:fs";
import path from "node:path";
import type { NextConfig } from "next";

// 本機開發與 Docker 共用專案根目錄的 .env；容器內由 docker compose 注入
const rootEnv = path.resolve(process.cwd(), "../../.env");
if (existsSync(rootEnv)) process.loadEnvFile(rootEnv);

// 後端位址：本機與 Docker 用 API_INTERNAL_URL；Render 由 render.yaml 帶入 API_ORIGIN（後端服務的 https 網址）
const rawApi = (process.env.API_INTERNAL_URL || process.env.API_ORIGIN || "http://127.0.0.1:8000").trim();
// 只填主機名稱（例如 xxx.onrender.com）時自動補上 https://
const api = (/^https?:\/\//i.test(rawApi) ? rawApi : `https://${rawApi}`).replace(/\/+$/, "");

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
];

const nextConfig: NextConfig = {
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  outputFileTracingRoot: process.cwd(),
  poweredByHeader: false,
  // 視覺分析可能超過 Next.js 代理預設的 30 秒
  experimental: { proxyTimeout: 180_000 },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/static/:path*", destination: `${api}/static/:path*` },
    ];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;
