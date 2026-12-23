"use client";

import Image from "next/image";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, errorText } from "@/lib/api";

type Reading = {
  amount: number | null;
  payee_account_digits: string | null;
  payee_name: string | null;
  transaction_time: string | null;
  transaction_ref: string | null;
  signs_of_editing: boolean;
  confidence: number;
};

type Receipt = {
  id: number;
  order_no: string;
  plan_code: string;
  amount: number;
  status: "PROCESSING" | "PENDING_MANUAL" | "APPROVED" | "REJECTED";
  message: string | null;
  ai_result: Reading | null;
  has_image: boolean;
  created_at: string;
};

type QrImage = { source: "database" | "environment" | "file"; url: string };

type Overview = {
  twqr_image: QrImage | null;
  ephemeral_storage: boolean;
  revenue: number;
  paid_orders: number;
  duplicates: { order_no: string; amount: number; reference: string }[];
  receipts: Receipt[];
};

const statusText = { PROCESSING: "辨識中", PENDING_MANUAL: "待審核", APPROVED: "已入帳", REJECTED: "已拒絕" };

function Login({ onLogin }: { onLogin: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/admin/login", { method: "POST", body: JSON.stringify({ password }) });
      onLogin();
    } catch (reason) {
      setError(errorText(reason));
    }
  }

  return (
    <form onSubmit={submit} className="glass mx-auto mt-10 max-w-sm space-y-5 rounded-3xl p-8">
      <h1 className="font-display text-2xl font-semibold">管理後台</h1>
      <label className="block">
        <span className="mb-2 block text-sm text-mist">管理密碼</span>
        <input
          type="password"
          required
          autoComplete="current-password"
          className="field"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </label>
      {error && (
        <p role="alert" className="text-red-200">
          {error}
        </p>
      )}
      <button type="submit" className="btn-primary w-full">
        登入
      </button>
    </form>
  );
}

function ReceiptRow({ receipt, onAction }: { receipt: Receipt; onAction: (id: number, action: string) => void }) {
  const [confirming, setConfirming] = useState(false);
  const reading = receipt.ai_result;
  const open = receipt.status === "PENDING_MANUAL" || receipt.status === "PROCESSING";
  const image = `/api/v1/admin/receipts/${receipt.id}/image`;
  const facts: [string, string][] = reading
    ? [
        ["辨識金額", reading.amount === null ? "無法辨識" : `NT$${reading.amount}`],
        ["收款帳號", reading.payee_account_digits ?? "無法辨識"],
        ["收款戶名", reading.payee_name ?? "無法辨識"],
        ["交易時間", reading.transaction_time?.replace("T", " ") ?? "無法辨識"],
        ["交易序號", reading.transaction_ref ?? "無法辨識"],
        ["辨識信心", `${Math.round(reading.confidence * 100)}%${reading.signs_of_editing ? "，疑似經過修改" : ""}`],
      ]
    : [["AI 辨識", "未取得結果，請直接查看截圖"]];

  return (
    <li className="grid gap-5 py-6 sm:grid-cols-[8rem_1fr]">
      {receipt.has_image ? (
        <a href={image} target="_blank" rel="noreferrer">
          <Image
            unoptimized
            src={image}
            alt={`訂單 ${receipt.order_no} 的轉帳截圖，點擊放大`}
            width={128}
            height={176}
            className="h-44 w-32 rounded-xl border border-whisky/25 object-cover object-top"
          />
        </a>
      ) : (
        <p className="text-sm text-mist">截圖已依期限刪除</p>
      )}
      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="font-semibold">
            {receipt.order_no}
            <span className="ml-3 font-display text-xl text-amber">應收 NT${receipt.amount}</span>
          </h3>
          <span className={receipt.status === "PENDING_MANUAL" ? "font-semibold text-amber" : "text-mist"}>
            {statusText[receipt.status]}
          </span>
        </div>
        <p className="text-sm text-mist">
          上傳於 {new Date(receipt.created_at).toLocaleString("zh-TW")}
          {receipt.message && `，${receipt.message}`}
        </p>
        <dl className="mt-3 grid grid-cols-[5rem_1fr] gap-x-3 text-sm">
          {facts.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-mist">{label}</dt>
              <dd className="break-all">{value}</dd>
            </div>
          ))}
        </dl>
        {receipt.status !== "APPROVED" && (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            {confirming ? (
              <>
                <span className="text-sm">銀行 App 已確認收到 NT${receipt.amount}？</span>
                <button type="button" className="btn-primary text-sm" onClick={() => onAction(receipt.id, "approve")}>
                  確認入帳並解鎖
                </button>
                <button type="button" className="btn-ghost text-sm" onClick={() => setConfirming(false)}>
                  取消
                </button>
              </>
            ) : (
              <>
                <button type="button" className="btn-primary text-sm" onClick={() => setConfirming(true)}>
                  核准放行
                </button>
                {open && (
                  <button type="button" className="btn-ghost text-sm" onClick={() => onAction(receipt.id, "reject")}>
                    拒絕
                  </button>
                )}
              </>
            )}
          </div>
        )}
      </div>
    </li>
  );
}

type WaitlistItem = {
  id: number;
  contact: string;
  order_no: string | null;
  plan_code: string | null;
  created_at: string;
};
type WaitlistData = { total: number; limit: number; items: WaitlistItem[] };

export function AdminPanel() {
  const [data, setData] = useState<Overview | null>(null);
  const [waitlist, setWaitlist] = useState<WaitlistData | null>(null);
  const [view, setView] = useState<"loading" | "login" | "ready">("loading");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [ov, wl] = await Promise.all([
        api<Overview>("/admin/overview"),
        api<WaitlistData>("/admin/waitlist").catch(() => ({ total: 0, limit: 50, items: [] })),
      ]);
      setData(ov);
      setWaitlist(wl);
      setView("ready");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) setView("login");
      else setMessage(errorText(error));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (view !== "ready") return;
    const timer = setInterval(() => void refresh(), 20_000);
    return () => clearInterval(timer);
  }, [view, refresh]);

  async function act(id: number, action: string) {
    try {
      const { result } = await api<{ result: string }>(`/admin/receipts/${id}/${action}`, { method: "POST" });
      setMessage(
        {
          PAID: "已入帳，客戶頁面會自動解鎖",
          REJECTED: "已拒絕，客戶可以重新上傳",
          DUPLICATE_PAYMENT: "此訂單先前已付清，這筆為重複付款，請安排退款",
          REPLAY: "這筆付款先前已入帳，未重複計算",
        }[result] ?? "已處理",
      );
    } catch (error) {
      setMessage(errorText(error));
    }
    await refresh();
  }

  async function logout() {
    await api("/admin/logout", { method: "POST" }).catch(() => undefined);
    setData(null);
    setView("login");
  }

  if (view === "login") return <Login onLogin={() => void refresh()} />;
  if (!data) return <p className="py-24 text-center text-mist">{message || "載入中…"}</p>;

  const pending = data.receipts.filter((item) => item.status === "PENDING_MANUAL").length;
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-display text-3xl font-semibold">付款審核</h1>
        <div className="flex flex-wrap items-center gap-2">
          <a href="/api/v1/admin/export/json" download className="btn-ghost text-sm">
            匯出帳本 JSON
          </a>
          <a href="/api/v1/admin/export/csv" download className="btn-ghost text-sm">
            匯出帳本 CSV
          </a>
          <button type="button" onClick={() => void logout()} className="btn-ghost text-sm">
            登出
          </button>
        </div>
      </div>
      {data.ephemeral_storage && (
        <p role="alert" className="mt-6 rounded-2xl border border-red-400/40 bg-red-500/10 p-5 text-red-100">
          目前使用暫存資料庫，主機重啟後訂單、通行證與收款碼都會消失。正式收款前，請先將 DATABASE_URL 換成
          Supabase 連線字串。
        </p>
      )}
      <dl className="mt-8 grid grid-cols-3 gap-4 border-y border-whisky/15 py-5">
        {[
          ["待審核", `${pending} 筆`],
          ["付款訂單", `${data.paid_orders} 筆`],
          ["累計實收", `NT$${data.revenue.toLocaleString()}`],
        ].map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-mist">{label}</dt>
            <dd className="font-display text-2xl text-amber sm:text-3xl">{value}</dd>
          </div>
        ))}
      </dl>
      {message && (
        <p role="status" className="mt-5 rounded-2xl border border-amber/40 bg-amber/10 px-5 py-3">
          {message}
        </p>
      )}
      {data.duplicates.length > 0 && (
        <section className="mt-6 rounded-2xl border border-red-400/40 bg-red-500/10 p-5">
          <h2 className="font-semibold">重複付款，需要退款</h2>
          <ul className="mt-2 text-sm">
            {data.duplicates.map((item) => (
              <li key={item.reference} className="break-all">
                {item.order_no}，NT${item.amount}，{item.reference}
              </li>
            ))}
          </ul>
        </section>
      )}
      {data.receipts.length === 0 ? (
        <p className="py-20 text-center text-mist">還沒有轉帳截圖。客戶上傳後會出現在這裡。</p>
      ) : (
        <ul className="mt-4 divide-y divide-whisky/15">
          {data.receipts.map((receipt) => (
            <ReceiptRow key={receipt.id} receipt={receipt} onAction={(id, action) => void act(id, action)} />
          ))}
        </ul>
      )}

      <section className="mt-10 rounded-3xl border border-amber/35 bg-black/25 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-2xl font-semibold text-amber">
              早鳥 NT$99 候補名單（{waitlist?.total ?? 0} / {waitlist?.limit ?? 50}）
            </h2>
            <p className="mt-1 text-sm text-mist">
              藍新金流開通前，於結帳頁留下 Email 或 IG/Threads 帳號卡位的潛在付費名單。
            </p>
          </div>
          <a href="/api/v1/admin/waitlist/export.csv" download className="btn-primary text-sm">
            一鍵匯出早鳥名單 CSV
          </a>
        </div>
        {!waitlist || waitlist.items.length === 0 ? (
          <p className="py-8 text-center text-sm text-mist">目前尚無早鳥候補登記。</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-whisky/20 text-mist">
                <tr>
                  <th className="py-2 pr-4">#</th>
                  <th className="py-2 pr-4">聯絡方式</th>
                  <th className="py-2 pr-4">訂單編號</th>
                  <th className="py-2 pr-4">方案</th>
                  <th className="py-2">登記時間</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-whisky/10">
                {waitlist.items.map((item) => (
                  <tr key={item.id}>
                    <td className="py-2.5 pr-4 text-mist">{item.id}</td>
                    <td className="py-2.5 pr-4 font-medium text-cream">{item.contact}</td>
                    <td className="py-2.5 pr-4 text-mist">{item.order_no ?? "—"}</td>
                    <td className="py-2.5 pr-4 text-mist">{item.plan_code ?? "—"}</td>
                    <td className="py-2.5 text-mist">
                      {new Date(item.created_at).toLocaleString("zh-TW", { timeZone: "Asia/Taipei" })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
