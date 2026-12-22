import "server-only";

// Next.js 會在建置時把 process.env.NEXT_PUBLIC_* 直接換成建置當下的值（沒設就是 undefined），
// 連寫成 env.NEXT_PUBLIC_* 也一樣會被換掉，所以改成「執行時才組出變數名稱」再查 process.env，
// 確保 Render 在執行時注入的賣家資訊能即時顯示，修改後重新啟動即生效，不必重新建置。
function readRuntimeEnv(suffix: string, prefix = "NEXT_PUBLIC_"): string | undefined {
  const key = prefix + suffix;
  const value = process.env[key];
  return typeof value === "string" && value.trim() !== "" ? value : undefined;
}

const pending = "（待營運單位填寫）";

export function getMerchant() {
  return {
    // 對外只顯示品牌名稱，不顯示個人姓名或環境變數中的賣家全名
    name: "微光酒館",
    email: readRuntimeEnv("SUPPORT_EMAIL") || "",
    hours: readRuntimeEnv("SUPPORT_HOURS") || pending,
    // 依營運者指示，前台不公開客服電話與聯絡地址
    pending,
  };
}

// 與後端 config.py 相同順序：手動設定 → Render 自動配發 → 本機
export const getSiteUrl = () =>
  readRuntimeEnv("SITE_URL") || readRuntimeEnv("RENDER_EXTERNAL_URL", "") || "http://localhost:3000";
export const getLiffId = () => readRuntimeEnv("LIFF_ID") || "";
export const getPassDailyLimit = () => readRuntimeEnv("PASS_DAILY_LIMIT", "") || "10";
