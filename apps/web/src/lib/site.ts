import "server-only";

// 透過變數取值可避免 Next.js 在建置時把 NEXT_PUBLIC_* 寫死，
// 讓賣家資訊更新後只需重新啟動，不必重新建置。
const env: Record<string, string | undefined> = process.env;

const pending = "（待營運單位填寫）";

export function getMerchant() {
  return {
    name: env.NEXT_PUBLIC_MERCHANT_NAME || pending,
    email: env.NEXT_PUBLIC_SUPPORT_EMAIL || "",
    phone: env.NEXT_PUBLIC_SUPPORT_PHONE || pending,
    hours: env.NEXT_PUBLIC_SUPPORT_HOURS || pending,
    address: env.NEXT_PUBLIC_MERCHANT_ADDRESS || pending,
    pending,
  };
}

// 與後端 config.py 相同順序：手動設定 → Render 自動配發 → 本機
export const getSiteUrl = () => env.NEXT_PUBLIC_SITE_URL || env.RENDER_EXTERNAL_URL || "http://localhost:3000";
export const getLiffId = () => env.NEXT_PUBLIC_LIFF_ID || "";
export const getPassDailyLimit = () => env.PASS_DAILY_LIMIT || "10";
