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
        <nav aria-label="主要導覽" className="flex items-center gap-4 text-sm sm:gap-5">
          <Link href="/lounge" className="font-medium text-amber hover:text-cream">
            微醺包廂
          </Link>
          <Link href="/#plans" className="hidden text-mist hover:text-cream sm:inline">
            方案與價格
          </Link>
          <Link href="/contact" className="hidden text-mist hover:text-cream md:inline">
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
      <div className="mx-auto grid max-w-6xl gap-10 px-5 py-12 text-sm text-mist md:grid-cols-[1.2fr_0.9fr_1.6fr]">
        <div>
          <p className="font-display text-base text-cream">{merchant.name} Glimmer Tavern</p>
          <p className="mt-2 max-w-xs">情感對話策略分析、AI 虛擬角色溝通演練與數位內容服務</p>
          <p className="mt-2 max-w-xs text-xs">「酒館」為品牌名稱，本站僅提供數位內容，未販售酒類或任何實體商品。</p>
        </div>
        <nav aria-label="條款與政策">
          <ul className="space-y-2">
            <li>
              <Link href="/lounge" className="hover:text-whisky">
                微醺包廂
              </Link>
            </li>
            {legalLinks.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className="hover:text-whisky">
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="space-y-1.5 text-cream/90">
          <p>營運者：{merchant.operator}</p>
          <p>
            客服電話：
            <a href={"tel:" + merchant.phone} className="hover:text-whisky">
              {merchant.phone}
            </a>
          </p>
          <p>聯絡地址：{merchant.address}</p>
          <p className="break-all">
            客服信箱：
            <a href={"mailto:" + merchant.email} className="hover:text-whisky">
              {merchant.email}
            </a>
          </p>
          <p>服務時間：{merchant.hours}</p>
        </div>
      </div>
      <p className="border-t border-whisky/10 px-5 py-5 text-center text-xs text-mist">
        © {new Date().getFullYear()} {merchant.name} Glimmer Tavern
      </p>
    </footer>
  );
}
