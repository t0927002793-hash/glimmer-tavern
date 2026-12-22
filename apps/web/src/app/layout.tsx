import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { SiteFooter, SiteHeader } from "@/components/site-chrome";
import { SupportWidget } from "@/components/support-widget";
import { getSiteUrl } from "@/lib/site";
import "./globals.css";

// 賣家資訊於執行時讀取環境變數，因此不做靜態預先產生
export const dynamic = "force-dynamic";

const description = "上傳聊天截圖，取得對話潛台詞分析、情緒燈號、三組回訊建議與 45 秒語音錦囊，也可進入微醺包廂進行情境陪聊與對話演練。";

export function generateMetadata(): Metadata {
  return {
    metadataBase: new URL(getSiteUrl()),
    title: { default: "微光酒館｜情感對話策略分析", template: "%s｜微光酒館" },
    description,
    openGraph: { title: "微光酒館 Glimmer Tavern", description, locale: "zh_TW", type: "website" },
  };
}

export const viewport: Viewport = { themeColor: "#0b0b0f", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-Hant-TW">
      <body className="flex flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-ink focus:p-3">
          跳到主要內容
        </a>
        <SiteHeader />
        <main id="main" className="flex-1">
          {children}
        </main>
        <SiteFooter />
        <SupportWidget />
      </body>
    </html>
  );
}
