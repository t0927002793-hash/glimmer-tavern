// 訂單存取權杖只存在使用者自己的瀏覽器，不放進網址
const KEY = "glimmer.orders";
const LIMIT = 20;

export type SavedOrder = { orderNo: string; token: string; savedAt: string };

export function loadOrders(): SavedOrder[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(value) ? value : [];
  } catch {
    return [];
  }
}

export function saveOrder(orderNo: string, token: string) {
  const others = loadOrders().filter((item) => item.orderNo !== orderNo);
  const next = [{ orderNo, token, savedAt: new Date().toISOString() }, ...others].slice(0, LIMIT);
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // 無痕模式可能禁止寫入；本次頁面仍可正常使用
  }
}

export const findToken = (orderNo: string) => loadOrders().find((item) => item.orderNo === orderNo)?.token;
