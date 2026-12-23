"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorText, type Order, type PlanCode } from "@/lib/api";
import { findToken, loadOrders, saveOrder, type SavedOrder } from "@/lib/order-store";
import { CheckoutPanel } from "./checkout-panel";
import { LockedPreview, PreviewCard, ReportView } from "./report-view";
import { UploadForm } from "./upload-form";

type Props = { liffId: string; initialOrder: string; initialPlan: PlanCode; payment: string };

function useLineIdToken(liffId: string) {
  const token = useRef("");
  useEffect(() => {
    if (!liffId) return;
    void (async () => {
      try {
        const { default: liff } = await import("@line/liff");
        await liff.init({ liffId });
        const expires = liff.getDecodedIDToken()?.exp ?? 0;
        if (liff.isLoggedIn() && expires * 1000 > Date.now()) token.current = liff.getIDToken() ?? "";
      } catch {
        // LINE 身分為選用；初始化失敗時仍以訂單權杖使用服務
      }
    })();
  }, [liffId]);
  return token;
}

export function TavernApp({ liffId, initialOrder, initialPlan, payment }: Props) {
  const lineToken = useLineIdToken(liffId);
  const [order, setOrder] = useState<Order | null>(null);
  const [token, setToken] = useState("");
  const [recent, setRecent] = useState<SavedOrder[]>([]);
  const [loading, setLoading] = useState(Boolean(initialOrder));
  const [notice, setNotice] = useState(
    payment === "failed" ? "付款尚未完成。若您已被扣款，請保留付款紀錄並聯絡客服，我們會協助確認。" : "",
  );

  const open = useCallback(async (orderNo: string) => {
    const saved = findToken(orderNo);
    if (!saved) {
      setNotice("這個瀏覽器沒有此訂單的檢視憑證。請改用當時付款的瀏覽器開啟，或聯絡客服協助。");
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      setOrder(await api<Order>(`/orders/${orderNo}`, {}, saved));
      setToken(saved);
      window.history.replaceState(null, "", `/app?order=${orderNo}`);
    } catch (error) {
      setNotice(errorText(error));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setRecent(loadOrders());
    if (initialOrder) void open(initialOrder);
  }, [initialOrder, open]);

  const orderNo = order?.order_no;
  const waiting =
    order?.status === "PENDING_MANUAL" ||
    (order?.status === "PENDING" && payment === "success" && orderNo === initialOrder);
  useEffect(() => {
    if (!waiting || !orderNo) return;
    const timer = setInterval(() => {
      api<Order>(`/orders/${orderNo}`, {}, token)
        .then(setOrder)
        .catch(() => undefined);
    }, 6000);
    return () => clearInterval(timer);
  }, [waiting, orderNo, token]);

  function handleAnalyzed(accessToken: string, next: Order) {
    saveOrder(next.order_no, accessToken);
    setRecent(loadOrders());
    setToken(accessToken);
    setOrder(next);
    setNotice("");
    window.history.replaceState(null, "", `/app?order=${next.order_no}`);
    window.scrollTo({ top: 0 });
  }

  function reset() {
    setOrder(null);
    setToken("");
    setNotice("");
    window.history.replaceState(null, "", "/app");
    window.scrollTo({ top: 0 });
  }

  return (
    <div className="space-y-8">
      {notice && (
        <p role="status" className="rounded-2xl border border-amber/40 bg-amber/10 px-5 py-4">
          {notice}
        </p>
      )}
      {loading && <p className="py-24 text-center text-mist">正在取回您的報告…</p>}

      {!loading && !order && (
        <>
          <UploadForm lineToken={lineToken} onAnalyzed={handleAnalyzed} />
          {recent.length > 0 && (
            <section aria-labelledby="recent">
              <h2 id="recent" className="text-lg font-semibold">
                這台裝置上的報告
              </h2>
              <ul className="mt-3 divide-y divide-whisky/15 border-y border-whisky/15">
                {recent.slice(0, 5).map((item) => (
                  <li key={item.orderNo}>
                    <button
                      type="button"
                      onClick={() => void open(item.orderNo)}
                      className="flex w-full justify-between gap-4 py-3 text-left hover:text-amber"
                    >
                      <span>{item.orderNo}</span>
                      <span className="text-sm text-mist">{new Date(item.savedAt).toLocaleDateString("zh-TW")}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      {!loading && order && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-mist">
              訂單編號 <span className="text-cream">{order.order_no}</span>
            </p>
            <button type="button" onClick={reset} className="btn-ghost text-sm">
              分析另一段對話
            </button>
          </div>
          <PreviewCard preview={order.preview} />
          {order.report ? (
            <ReportView order={order} report={order.report} token={token} />
          ) : (
            <>
              <LockedPreview sections={order.locked_sections} replyPreviews={order.preview.reply_previews} />
              <CheckoutPanel
                key={order.order_no}
                order={order}
                token={token}
                initialPlan={order.plan_code ?? initialPlan}
                confirming={waiting && order.status === "PENDING"}
                onOrder={setOrder}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}
