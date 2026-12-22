import type { Metadata } from "next";
import { getMerchant } from "@/lib/site";

export const metadata: Metadata = { title: "聯絡我們與賣家資訊" };

export default function ContactPage() {
  const merchant = getMerchant();
  const rows = [
    ["營運單位／賣家", merchant.name],
    ["客服電話", merchant.phone],
    ["服務時間", merchant.hours],
    ["聯絡地址", merchant.address],
    ["服務項目", "AI 情感對話策略分析與數位內容服務"],
  ];
  return (
    <div className="mx-auto max-w-3xl px-5 pt-14">
      <h1 className="font-display text-4xl font-semibold">聯絡我們與賣家資訊</h1>
      <p className="mt-6 text-lg text-cream/90">
        訂單、付款、退款或個人資料問題，都可以直接聯絡我們。來信請附上訂單編號，處理會更快。
      </p>
      <dl className="glass mt-10 divide-y divide-whisky/15 rounded-3xl px-6 sm:px-8">
        <div className="grid gap-1 py-5 sm:grid-cols-[10rem_1fr]">
          <dt className="text-mist">客服信箱</dt>
          <dd className="break-all">
            {merchant.email ? (
              <a href={`mailto:${merchant.email}`} className="text-amber underline underline-offset-4">
                {merchant.email}
              </a>
            ) : (
              merchant.pending
            )}
          </dd>
        </div>
        {rows.map(([label, value]) => (
          <div key={label} className="grid gap-1 py-5 sm:grid-cols-[10rem_1fr]">
            <dt className="text-mist">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
