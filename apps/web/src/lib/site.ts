import "server-only";

// Next.js 會在建置時把 process.env.NEXT_PUBLIC_* 直接換成建置當下的值，
// 改成執行時動態組出變數名稱，確保 Render 注入的賣家資訊即時生效。
function readRuntimeEnv(suffix: string, prefix = "NEXT_PUBLIC_"): string | undefined {
  const key = prefix + suffix;
  const value = process.env[key];
  return typeof value === "string" && value.trim() !== "" ? value : undefined;
}

const pending = "（待營運單位填寫）";

export function getMerchant() {
  return {
    name: readRuntimeEnv("MERCHANT_NAME") || "微光酒館",
    operator: readRuntimeEnv("OPERATOR_NAME") || "李守澄",
    phone: readRuntimeEnv("SUPPORT_PHONE") || "0972876695",
    address: readRuntimeEnv("MERCHANT_ADDRESS") || "高雄市小港區德文街75號",
    email: readRuntimeEnv("SUPPORT_EMAIL") || "t0927002793@gmail.com",
    hours: readRuntimeEnv("SUPPORT_HOURS") || "每日 10:00–22:00",
    pending,
  };
}

export const getSiteUrl = () =>
  readRuntimeEnv("SITE_URL") || readRuntimeEnv("RENDER_EXTERNAL_URL", "") || "http://localhost:3000";
export const getLiffId = () => readRuntimeEnv("LIFF_ID") || "";
export const getPassDailyLimit = () => readRuntimeEnv("PASS_DAILY_LIMIT", "") || "10";
