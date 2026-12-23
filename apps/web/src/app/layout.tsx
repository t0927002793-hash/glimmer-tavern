import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { SiteFooter, SiteHeader } from "@/components/site-chrome";
import { SupportWidget } from "@/components/support-widget";
import "./globals.css";

export function generateMetadata(): Metadata {
  const description = "今晚不想一個人待著？推開微光酒館暗門，選一個讓你放鬆的聲音，深夜文字陪聊或直接撥通微醺語音電話。";
  return {
    metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL || "https://glimmer-tavern.onrender.com"),
    title: { default: "微光酒館｜深夜文字陪聊 × 微醺語音通話", template: "%s｜微光酒館" },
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
