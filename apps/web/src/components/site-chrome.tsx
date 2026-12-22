import Link from "next/link";
import { getMerchant } from "@/lib/site";

export const legalLinks = [
  { href: "/terms", label: "服務條款" },
  { href: "/privacy", label: "隱私權政策" },
  { href: "/refund", label: "數位商品退款政策" },
  { href: "/contact", label: "聯絡我們與賣家資訊" },
];

function Mark() {
  return (
    <svg viewBox="0 0 32 32" className="size-7" aria-hidden="true">
      <path d="M8 7h16l-2 18H10z" fill="none" stroke="#d4a373" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M9.1 16h13.8l-1 8H10.1z" fill="#e09f3e" className="ember" />
    </svg>
  );
}

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-40 border-b border-whisky/10 bg-ink/80 backdrop-blur-lg">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
        <Link href="/" className="flex items-center gap-2.5">
          <Mark />
          <span className="font-display text-lg font-semibold tracking-wider">微光酒館</span>
        </Link>
        <nav aria-label="主要導覽" className="flex items-center gap-5 text-sm">
          <Link href="/#plans" className="hidden text-mist hover:text-cream sm:inline">
            方案與價格
          </Link>
          <Link href="/contact" className="hidden text-mist hover:text-cream sm:inline">
            聯絡我們
          </Link>
          <Link href="/app" className="btn-ghost text-sm">
            開始分析
          </Link>
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  const merchant = getMerchant();
  return (
    <footer className="mt-24 border-t border-whisky/10 bg-black/30">
      <div className="mx-auto grid max-w-6xl gap-10 px-5 py-12 text-sm text-mist md:grid-cols-[1.3fr_1fr_1.5fr]">
        <div>
          <p className="font-display text-base text-cream">微光酒館 Glimmer Tavern</p>
          <p className="mt-2 max-w-xs">AI 情感對話策略分析與數位內容服務</p>
          <p className="mt-2 max-w-xs text-xs">「酒館」為品牌名稱，本站僅提供數位內容，未販售酒類或任何實體商品。</p>
        </div>
        <nav aria-label="條款與政策">
          <ul className="space-y-2">
            {legalLinks.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className="hover:text-whisky">
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <dl className="grid grid-cols-[5rem_1fr] gap-x-3 gap-y-1.5">
          <dt>賣家名稱</dt>
          <dd className="text-cream/90">{merchant.name}</dd>
          <dt>客服信箱</dt>
          <dd className="break-all text-cream/90">
            {merchant.email ? <a href={`mailto:${merchant.email}`}>{merchant.email}</a> : merchant.pending}
          </dd>
          <dt>客服電話</dt>
          <dd className="text-cream/90">{merchant.phone}</dd>
          <dt>服務時間</dt>
          <dd className="text-cream/90">{merchant.hours}</dd>
          <dt>聯絡地址</dt>
          <dd className="text-cream/90">{merchant.address}</dd>
        </dl>
      </div>
      <p className="border-t border-whisky/10 px-5 py-5 text-center text-xs text-mist">
        © {new Date().getFullYear()} 微光酒館 Glimmer Tavern
      </p>
    </footer>
  );
}
