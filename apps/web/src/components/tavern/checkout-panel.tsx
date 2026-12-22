"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { api, errorText, type Checkout, type Order, type PlanCode } from "@/lib/api";
import { CopyButton } from "./copy-button";
import { IMAGE_ACCEPT } from "./upload-form";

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

export function CheckoutPanel({ order, token, initialPlan, confirming, onOrder }: Props) {
  const [plan, setPlan] = useState<PlanCode>(initialPlan);
  const [agreed, setAgreed] = useState(false);
  const [checkout, setCheckout] = useState<Checkout | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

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

  const verifyReceipt = (file: File) =>
    run("receipt", async () => {
      const body = new FormData();
      body.set("order_no", order.order_no);
      body.set("image", file);
      const result = await api<{ result: string; message: string; order: Order }>(
        "/payments/twqr/verify",
        { method: "POST", body },
        token,
      );
      onOrder(result.order);
      if (result.result === "REJECTED") setError(result.message);
    });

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

          {checkout.twqr && (
            <TwqrPanel
              info={checkout.twqr}
              amount={checkout.amount}
              busy={busy === "receipt"}
              disabled={Boolean(busy)}
              onReceipt={(file) => void verifyReceipt(file)}
            />
          )}
          {!checkout.newebpay && !checkout.twqr && <p>付款服務設定中，請稍後再試或聯絡客服。</p>}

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

function TwqrPanel(props: {
  info: NonNullable<Checkout["twqr"]>;
  amount: number;
  busy: boolean;
  disabled: boolean;
  onReceipt: (file: File) => void;
}) {
  const { info, amount } = props;
  return (
    <div className="rounded-2xl bg-black/25 p-5 sm:p-6">
      <h3 className="text-lg font-semibold">掃碼轉帳</h3>
      <div className="mt-5 grid gap-6 sm:grid-cols-[13rem_1fr]">
        {info.image_url ? (
          <div className="text-center">
            <Image
              unoptimized
              src={info.image_url}
              alt={`${info.bank_name} TWQR 收款碼`}
              width={208}
              height={208}
              className="mx-auto h-auto w-52 rounded-xl bg-white p-2"
            />
            <a href={info.image_url} download className="mt-3 inline-block text-sm text-whisky underline">
              儲存收款碼
            </a>
          </div>
        ) : (
          <p className="grid min-h-52 place-items-center rounded-xl border border-dashed border-whisky/35 p-5 text-center text-sm text-mist">
            收款碼準備中，請稍後再試，或聯絡客服取得付款方式
          </p>
        )}
        <ol className="list-decimal space-y-3 pl-5">
          <li>用支援 TWQR 的銀行 App 掃描，或先儲存收款碼再從相簿讀取。</li>
          <li>
            <span className="flex flex-wrap items-center gap-3">
              輸入金額 NT${amount}
              <CopyButton text={String(amount)} label="複製金額" />
            </span>
          </li>
          <li>
            確認收款銀行為{info.bank_name}
            {info.account_last5 && `，帳號末五碼 ${info.account_last5}`}
            {info.account_name && `，戶名 ${info.account_name}`}。
          </li>
          <li>轉帳成功後截圖，需看得到金額、交易時間與交易序號。</li>
        </ol>
      </div>
      <label
        className={`btn-primary mt-6 w-full has-focus-visible:outline-2 has-focus-visible:outline-cream ${
          props.disabled ? "pointer-events-none opacity-60" : ""
        }`}
      >
        <input
          type="file"
          accept={IMAGE_ACCEPT}
          className="sr-only"
          disabled={props.disabled}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) props.onReceipt(file);
          }}
        />
        {props.busy ? "正在核對付款，請稍候…" : "我已轉帳，上傳成功截圖"}
      </label>
    </div>
  );
}
