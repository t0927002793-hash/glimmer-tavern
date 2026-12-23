"use client";

import Link from "next/link";
import { useState } from "react";
import { api, errorText, type Checkout, type Order, type PlanCode } from "@/lib/api";

const NEWEBPAY_PENDING =
  "本站採用藍新金流（NewebPay）第三方安全支付（信用卡／ATM 虛擬帳號／超商代碼），金流通道開通作業中";

const plans: { code: PlanCode; name: string; price: number; note: string }[] = [
  { code: "SINGLE_199", name: "單次完整報告", price: 199, note: "解鎖這段對話的完整分析與語音錦囊" },
  { code: "PASS_599", name: "7 日通行證", price: 599, note: "7 日內無限暢聊微醺包廂 ＋ 每日 10 次截圖深度分析與語音錦囊" },
];

type Props = {
  order: Order;
  token: string;
  initialPlan: PlanCode;
  confirming: boolean;
  onOrder: (order: Order) => void;
};

function submitToGateway(form: { action: string; fields: Record<string, string> }) {
  const element = document.createElement("form");
  element.method = "POST";
  element.action = form.action;
  for (const [name, value] of Object.entries(form.fields)) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    element.append(input);
  }
  document.body.append(element);
  element.submit();
}

export function CheckoutPanel({ order, token, initialPlan, confirming }: Props) {
  const [plan, setPlan] = useState<PlanCode>(initialPlan);
  const [agreed, setAgreed] = useState(false);
  const [checkout, setCheckout] = useState<Checkout | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [waitlistContact, setWaitlistContact] = useState("");
  const [waitlistBusy, setWaitlistBusy] = useState(false);
  const [waitlistDone, setWaitlistDone] = useState("");
  const [waitlistErr, setWaitlistErr] = useState("");

  async function run(name: string, task: () => Promise<void>) {
    setBusy(name);
    setError("");
    try {
      await task();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy("");
    }
  }

  const startCheckout = () =>
    run("checkout", async () => {
      const body = JSON.stringify({ plan_code: plan, agree_terms: agreed });
      setCheckout(await api<Checkout>(`/orders/${order.order_no}/checkout`, { method: "POST", body }, token));
    });

  const payOnline = () =>
    run("online", async () => {
      const body = JSON.stringify({ order_no: order.order_no });
      submitToGateway(await api("/payments/newebpay/create", { method: "POST", body }, token));
    });

  async function submitWaitlist(event: React.FormEvent) {
    event.preventDefault();
    const cleaned = waitlistContact.trim();
    if (cleaned.length < 3) {
      setWaitlistErr("請輸入有效的 Email 或 IG／Threads 帳號");
      return;
    }
    setWaitlistBusy(true);
    setWaitlistErr("");
    setWaitlistDone("");
    try {
      const res = await api<{ ok: boolean; message: string; remaining_spots?: number }>("/waitlist", {
        method: "POST",
        body: JSON.stringify({
          contact: cleaned,
          order_no: checkout?.order_no ?? order.order_no,
          plan_code: checkout?.plan_code ?? plan,
        }),
      });
      setWaitlistDone(res.message);
      setWaitlistContact("");
    } catch (reason) {
      setWaitlistErr(errorText(reason));
    } finally {
      setWaitlistBusy(false);
    }
  }

  if (order.status === "PENDING_MANUAL" || confirming) {
    return (
      <section className="rounded-3xl border border-amber/50 bg-amber/10 p-7 text-center" role="status">
        <h2 className="font-display text-2xl font-semibold">正在確認您的付款</h2>
        <p className="mt-3">
          {confirming ? "金流結果回傳中，完成後會自動解鎖。" : (order.receipt?.message ?? "已轉由專人確認付款。")}
        </p>
        <p className="mt-2 text-sm text-mist">
          確認後本頁會自動顯示完整報告。您可以先離開，稍後用同一個瀏覽器回到「開始分析」查看。
        </p>
      </section>
    );
  }

  return (
    <section className="glass rounded-3xl p-6 sm:p-8" aria-labelledby="checkout-title">
      <h2 id="checkout-title" className="font-display text-2xl font-semibold">
        {checkout ? "完成付款" : "解鎖完整報告"}
      </h2>

      {!checkout && (
        <>
          <fieldset className="mt-5 grid gap-3 sm:grid-cols-2">
            <legend className="sr-only">選擇方案</legend>
            {plans.map((item) => (
              <label
                key={item.code}
                className="rounded-2xl border border-whisky/25 p-5 has-checked:border-amber has-checked:bg-amber/10 has-focus-visible:outline-2 has-focus-visible:outline-amber"
              >
                <input
                  type="radio"
                  name="plan"
                  className="sr-only"
                  checked={plan === item.code}
                  onChange={() => setPlan(item.code)}
                />
                <span className="flex items-baseline justify-between gap-2">
                  <span className="font-semibold">{item.name}</span>
                  <span className="font-display text-2xl text-amber">NT${item.price}</span>
                </span>
                <span className="mt-2 block text-sm text-mist">{item.note}</span>
              </label>
            ))}
          </fieldset>
          <label className="mt-6 flex gap-3 text-sm">
            <input
              type="checkbox"
              checked={agreed}
              onChange={(event) => setAgreed(event.target.checked)}
              className="mt-1 size-5 shrink-0 accent-amber"
            />
            <span>
              我已閱讀並同意
              <PolicyLink href="/terms">《服務條款》</PolicyLink>
              <PolicyLink href="/privacy">《隱私權政策》</PolicyLink>與
              <PolicyLink href="/refund">《數位商品退款政策》</PolicyLink>
              {plan === "PASS_599"
                ? "。7 日通行證的通行碼未啟用前 7 日內可申請全額退費；啟用後依未到期天數比例計算退費。"
                : "，並同意付款後立即提供數位內容，因此不適用 7 日無條件退貨。"}
            </span>
          </label>
          <button
            type="button"
            onClick={() => void startCheckout()}
            disabled={!agreed || Boolean(busy)}
            className="btn-primary mt-6 w-full text-lg"
          >
            {busy ? "處理中…" : `前往付款 NT$${plans.find((item) => item.code === plan)?.price}`}
          </button>
        </>
      )}

      {checkout && (
        <div className="mt-5 space-y-8">
          <dl className="grid grid-cols-[5rem_1fr] gap-y-2">
            <dt className="text-mist">方案</dt>
            <dd>{checkout.plan_name}</dd>
            <dt className="text-mist">訂單編號</dt>
            <dd>{checkout.order_no}</dd>
            <dt className="text-mist">應付金額</dt>
            <dd className="font-display text-3xl font-semibold text-amber">NT${checkout.amount}</dd>
          </dl>

          {checkout.newebpay && (
            <button
              type="button"
              onClick={() => void payOnline()}
              disabled={Boolean(busy)}
              className="btn-primary w-full text-lg"
            >
              {busy === "online" ? "正在前往藍新金流…" : "前往藍新金流安全付款"}
            </button>
          )}

          {!checkout.newebpay && (
            <div className="space-y-5">
              <div className="rounded-2xl border border-amber/40 bg-amber/10 p-6 text-center" role="status">
                <p className="text-sm tracking-wide text-mist">付款方式</p>
                <p className="mt-3 text-lg font-semibold leading-relaxed text-cream">
                  {checkout.status_message ?? NEWEBPAY_PENDING}
                </p>
                <p className="mt-3 text-sm text-mist">
                  通道開通後即可在此直接付款，付款成功由系統自動對帳並即時開通。如有疑問，請來信{" "}
                  <a href="mailto:t0927002793@gmail.com" className="text-whisky underline underline-offset-4">
                    t0927002793@gmail.com
                  </a>
                  。
                </p>
              </div>

              <div className="rounded-2xl border border-amber/55 bg-gradient-to-br from-amber/15 via-black/40 to-whisky/10 p-6">
                <p className="text-base font-semibold leading-relaxed text-amber">
                  🔥 首發限量搶先卡位：留下 Email 或 IG/Threads 帳號，金流開通第一時間寄送『NT$99 首發半價解鎖碼』（限額前 50 名）
                </p>
                <form onSubmit={(e) => void submitWaitlist(e)} className="mt-4 flex flex-col gap-3 sm:flex-row">
                  <input
                    type="text"
                    value={waitlistContact}
                    onChange={(e) => setWaitlistContact(e.target.value)}
                    placeholder="輸入 Email 或 @IG / Threads 帳號"
                    maxLength={160}
                    className="flex-1 rounded-xl border border-whisky/35 bg-black/45 px-4 py-3 text-sm text-cream placeholder:text-mist/70 focus:border-amber focus:outline-none"
                    aria-label="Email 或 IG/Threads 帳號"
                  />
                  <button
                    type="submit"
                    disabled={waitlistBusy}
                    className="btn-primary shrink-0 px-6 py-3 text-sm font-semibold"
                  >
                    {waitlistBusy ? "卡位中…" : "搶先卡位 NT$99 名額"}
                  </button>
                </form>
                {waitlistDone && (
                  <p role="status" className="mt-3 rounded-xl border border-emerald-400/40 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-200">
                    ✓ {waitlistDone}
                  </p>
                )}
                {waitlistErr && (
                  <p role="alert" className="mt-3 rounded-xl border border-red-400/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-200">
                    {waitlistErr}
                  </p>
                )}
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={() => {
              setCheckout(null);
              setError("");
            }}
            disabled={Boolean(busy)}
            className="text-sm text-whisky underline underline-offset-4"
          >
            更換方案
          </button>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-5 rounded-2xl border border-red-400/40 bg-red-500/10 px-5 py-3 text-red-200">
          {error}。若您已完成付款，請
          <Link href="/contact" className="underline underline-offset-4">
            聯絡客服
          </Link>
          協助確認。
        </p>
      )}
    </section>
  );
}

function PolicyLink({ href, children }: { href: string; children: string }) {
  return (
    <Link href={href} target="_blank" className="text-whisky underline underline-offset-4">
      {children}
    </Link>
  );
}
