import { existsSync } from "node:fs";
import path from "node:path";
import type { NextConfig } from "next";

// 本機開發與 Docker 共用專案根目錄的 .env；容器內由 docker compose 注入
const rootEnv = path.resolve(process.cwd(), "../../.env");
if (existsSync(rootEnv)) process.loadEnvFile(rootEnv);

// 建置時寫入轉送規則。本機與 Render 單一容器都在同一台機器；docker compose 以 API_INTERNAL_URL 指向 api 容器
const api = process.env.API_INTERNAL_URL || "http://127.0.0.1:8000";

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
