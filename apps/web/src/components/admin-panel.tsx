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

type ElevenLabsQuota = {
  available: boolean;
  error: string | null;
  tier: string | null;
  character_count: number | null;
  character_limit: number | null;
  remaining_characters: number | null;
  usage_percent: number | null;
  estimated_paid_orders: number | null;
  next_reset_unix: number | null;
  next_reset_iso: string | null;
  alert_level: "green" | "yellow" | "red" | "unknown";
  alert_message: string;
  daily_free_lounge_tts_count: number;
  daily_free_lounge_tts_limit: number;
  lounge_throttle_remaining_threshold: number;
  lounge_throttle_active: boolean;
};

type Overview = {
  twqr_image: QrImage | null;
  ephemeral_storage: boolean;
  revenue: number;
  paid_orders: number;
  elevenlabs_quota?: ElevenLabsQuota;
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


function ElevenLabsQuotaBanner({
  quota,
  onRefresh,
  refreshing,
}: {
  quota?: ElevenLabsQuota;
  onRefresh: () => void;
  refreshing: boolean;
}) {
  if (!quota) return null;
  const levelStyles: Record<ElevenLabsQuota["alert_level"], { border: string; badge: string; dot: string; label: string; bar: string }> = {
    green: {
      border: "border-emerald-400/35 bg-emerald-500/10",
      badge: "border-emerald-400/40 bg-emerald-500/20 text-emerald-200",
      dot: "bg-emerald-400",
      label: "綠燈充裕",
      bar: "bg-emerald-400",
    },
    yellow: {
      border: "border-amber-400/50 bg-amber-500/15",
      badge: "border-amber-400/50 bg-amber-500/25 text-amber-100",
      dot: "bg-amber-400",
      label: "黃燈警示（< 8,000 點）",
      bar: "bg-amber-400",
    },
    red: {
      border: "border-red-400/60 bg-red-500/15",
      badge: "border-red-400/60 bg-red-500/25 text-red-100",
      dot: "bg-red-400",
      label: "紅燈告急（建議升級 $11 Creator）",
      bar: "bg-red-400",
    },
    unknown: {
      border: "border-whisky/30 bg-black/25",
      badge: "border-whisky/30 bg-white/10 text-mist",
      dot: "bg-mist",
      label: "暫無數據",
      bar: "bg-mist",
    },
  };
  const st = levelStyles[quota.alert_level] ?? levelStyles.unknown;
  const pct = quota.usage_percent ?? 0;
  const resetText = quota.next_reset_iso
    ? new Date(quota.next_reset_iso).toLocaleString("zh-TW", { timeZone: "Asia/Taipei" })
    : "—";

  return (
    <section className={`mt-6 rounded-3xl border p-6 ${st.border}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="font-display text-xl font-semibold text-cream">ElevenLabs 語音點數守門員</h2>
          <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-xs font-medium ${st.badge}`}>
            <span className={`h-2 w-2 rounded-full ${st.dot}`} />
            {st.label}
          </span>
          <span
            className={`inline-flex items-center rounded-full border px-3 py-0.5 text-xs font-medium ${
              quota.lounge_throttle_active
                ? "border-amber-400/50 bg-amber-500/20 text-amber-100"
                : "border-whisky/30 bg-black/30 text-mist"
            }`}
          >
            {quota.lounge_throttle_active ? "包廂節流閥：已啟用（0 扣點預錄彩蛋）" : "包廂節流閥：待機（即時生成＋快取）"}
          </span>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={refreshing}
          className="btn-ghost text-xs disabled:opacity-50"
        >
          {refreshing ? "同步中…" : "即時同步點數"}
        </button>
      </div>

      <p className="mt-2 text-sm text-cream/90">{quota.alert_message}</p>

      {quota.available ? (
        <>
          <div className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-black/40">
            <div className={`h-full rounded-full transition-all ${st.bar}`} style={{ width: `${Math.min(100, Math.max(2, pct))}%` }} />
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-5">
            <div>
              <dt className="text-xs text-mist">剩餘點數</dt>
              <dd className="font-display text-xl text-amber">
                {(quota.remaining_characters ?? 0).toLocaleString()}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-mist">已用 / 總額度</dt>
              <dd className="text-sm font-medium text-cream">
                {(quota.character_count ?? 0).toLocaleString()} / {(quota.character_limit ?? 0).toLocaleString()}（{pct}%）
              </dd>
            </div>
            <div>
              <dt className="text-xs text-mist">預估可支撐付費單數</dt>
              <dd className="font-display text-xl text-cream">
                約 {(quota.estimated_paid_orders ?? 0).toLocaleString()} 單
              </dd>
            </div>
            <div>
              <dt className="text-xs text-mist">今日包廂動態語音</dt>
              <dd className="text-sm font-medium text-cream">
                {quota.daily_free_lounge_tts_count} / {quota.daily_free_lounge_tts_limit} 次
              </dd>
            </div>
            <div>
              <dt className="text-xs text-mist">下次重置（台北時間）</dt>
              <dd className="text-xs font-medium text-cream">{resetText}</dd>
            </div>
          </dl>
        </>
      ) : (
        <p className="mt-3 text-xs text-mist">
          {quota.error ?? "無法取得即時用量"}｜今日包廂動態語音：{quota.daily_free_lounge_tts_count} / {quota.daily_free_lounge_tts_limit} 次
        </p>
      )}
    </section>
  );
}


type ManualPass = {
  code: string;
  plan: "seven_day" | "single_night" | "vip_black" | null;
  is_permanent?: boolean;
  telemetry?: {
    last_active_at: string | null;
    primary_role: string | null;
    role_counts: Record<string, number>;
    total_text_turns: number;
    voice_date: string;
    today_voice_turns: number;
    voice_daily_limit: number;
    warmth_degree: number | null;
  };
  memory_preview?: {
    preferred_nickname: string;
    habit_count: number;
    habit_summary: string;
    memory_rows: number;
  };
  label: string | null;
  hours: number | null;
  note: string;
  starts_at: string;
  expires_at: string;
  active: boolean;
};

function ManualPassIssuer() {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<"seven_day" | "single_night" | "vip_black" | null>(null);
  const [latest, setLatest] = useState<ManualPass | null>(null);
  const [items, setItems] = useState<ManualPass[]>([]);
  const [msg, setMsg] = useState("");
  const [copied, setCopied] = useState("");

  const load = useCallback(async () => {
    try {
      const r = await api<{ items: ManualPass[] }>("/admin/passes/manual");
      setItems(r.items);
    } catch (error) {
      setMsg(errorText(error));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function issue(plan: "seven_day" | "single_night" | "vip_black") {
    setBusy(plan);
    setMsg("");
    try {
      const r = await api<ManualPass>("/admin/passes/manual", { method: "POST", body: JSON.stringify({ plan, note }) });
      setLatest({ ...r, active: true });
      setNote("");
      await load();
    } catch (error) {
      setMsg(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  async function copy(code: string) {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(code);
      setTimeout(() => setCopied(""), 2000);
    } catch {
      setMsg("無法自動複製，請長按通行碼手動複製");
    }
  }

  const entryLink = (code: string) => window.location.origin + "/lounge?pass=" + encodeURIComponent(code);
  async function copyLink(code: string) {
    try {
      await navigator.clipboard.writeText(entryLink(code));
      setCopied("link:" + code);
      setTimeout(() => setCopied(""), 2000);
    } catch {
      setMsg("無法自動複製，請手動複製：" + entryLink(code));
    }
  }
  const roleName = (r: string | null | undefined) =>
    ({ bartender: "吧檯", listener: "傾聽者", crush_sim: "心動對象" } as Record<string, string>)[r ?? ""] ?? "—";

  const fmt = (iso: string) => new Date(iso).toLocaleString("zh-TW", { timeZone: "Asia/Taipei" });

  return (
    <section className="mt-10 rounded-3xl border border-amber/35 bg-black/25 p-6">
      <h2 className="font-display text-xl text-cream">🔑 手動核發通行碼（私訊／轉帳接單備案）</h2>
      <p className="mt-2 text-xs text-mist">
        客人透過私訊或轉帳購買時，在這裡一鍵產碼，再把通行碼傳給客人，到包廂輸入即可解鎖。
      </p>
      <input
        className="field mt-4 w-full text-sm"
        value={note}
        maxLength={120}
        onChange={(e) => setNote(e.target.value)}
        placeholder="備註（選填）：客人 IG／LINE 帳號或轉帳末五碼"
      />
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <button type="button" disabled={busy !== null} onClick={() => void issue("seven_day")} className="btn-primary px-4 py-3 text-sm">
          {busy === "seven_day" ? "核發中…" : "一鍵核發 7 日專屬包廂通行碼（NT$599，168 小時）"}
        </button>
        <button type="button" disabled={busy !== null} onClick={() => void issue("single_night")} className="btn-primary px-4 py-3 text-sm">
          {busy === "single_night" ? "核發中…" : "一鍵核發單晚微光特調解鎖碼（NT$199，24 小時單晚通行）"}
        </button>
        <button type="button" disabled={busy !== null} onClick={() => void issue("vip_black")} className="btn-primary border border-amber/70 bg-black px-4 py-3 text-sm text-amber">
          {busy === "vip_black" ? "核發中…" : "♾️ 核發永久 VIP 黑卡（全角色通用）"}
        </button>
      </div>
      {msg && <p className="mt-3 text-xs text-rose-300">{msg}</p>}
      {latest && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-2xl border border-amber/40 bg-amber/10 px-4 py-3">
          <span className="font-mono text-lg tracking-wider text-amber">{latest.code}</span>
          <button type="button" onClick={() => void copy(latest.code)} className="btn-ghost px-3 py-1.5 text-xs">
            {copied === latest.code ? "已複製 ✓" : "一鍵複製"}
          </button>
          <button type="button" onClick={() => void copyLink(latest.code)} className="btn-ghost px-3 py-1.5 text-xs">
            {copied === "link:" + latest.code ? "連結已複製 ✓" : "🔗 複製專屬入座連結"}
          </button>
          <span className="text-xs text-mist">
            {latest.label}｜{latest.is_permanent ? "永久有效" : "到期 " + fmt(latest.expires_at)}
          </span>
        </div>
      )}
      <h3 className="mt-6 text-sm font-semibold text-cream">最近手動核發的通行碼・封測體驗觀察</h3>
      {items.length === 0 ? (
        <p className="mt-2 text-xs text-mist">尚未手動核發任何通行碼。</p>
      ) : (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-whisky/20 text-mist">
              <tr>
                <th className="py-2 pr-4">通行碼／入座連結</th>
                <th className="py-2 pr-4">方案</th>
                <th className="py-2 pr-4">備註</th>
                <th className="py-2 pr-4">到期</th>
                <th className="py-2 pr-4">狀態</th>
                <th className="py-2 pr-4">最後活躍</th>
                <th className="py-2 pr-4">主要互動角色</th>
                <th className="py-2 pr-4">累計文字輪數</th>
                <th className="py-2 pr-4">今日語音／通話</th>
                <th className="py-2 pr-4">微醺默契度</th>
                <th className="py-2">記憶萃取預覽</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-whisky/10">
              {items.map((it) => {
                const t = it.telemetry;
                const m = it.memory_preview;
                return (
                <tr key={it.code}>
                  <td className="py-2 pr-4">
                    <button type="button" onClick={() => void copy(it.code)} className="font-mono text-cream underline-offset-2 hover:underline" title="點一下複製">
                      {copied === it.code ? "已複製 ✓" : it.code}
                    </button>
                    <button type="button" onClick={() => void copyLink(it.code)} className="mt-1 block whitespace-nowrap text-amber underline-offset-2 hover:underline">
                      {copied === "link:" + it.code ? "連結已複製 ✓" : "🔗 複製專屬入座連結"}
                    </button>
                  </td>
                  <td className="py-2 pr-4 text-mist">{it.label ?? "—"}</td>
                  <td className="py-2 pr-4 text-mist">{it.note || "—"}</td>
                  <td className="py-2 pr-4 text-mist">{it.is_permanent ? "永久" : fmt(it.expires_at)}</td>
                  <td className="py-2 pr-4 text-mist">{it.active ? "有效" : "已到期"}</td>
                  <td className="py-2 pr-4 whitespace-nowrap text-mist">{t?.last_active_at ? fmt(t.last_active_at) : "尚未使用"}</td>
                  <td className="py-2 pr-4 text-mist">{roleName(t?.primary_role)}</td>
                  <td className="py-2 pr-4 text-mist">{t?.total_text_turns ?? 0}</td>
                  <td className="py-2 pr-4 text-mist">{(t?.today_voice_turns ?? 0) + " / " + (t?.voice_daily_limit ?? 20)}</td>
                  <td className="py-2 pr-4 text-mist">{t?.warmth_degree != null ? t.warmth_degree + "°" : "—"}</td>
                  <td className="py-2 text-mist">
                    {m && (m.preferred_nickname || m.habit_count > 0)
                      ? "稱呼：" + (m.preferred_nickname || "—") + "｜習慣 " + m.habit_count + " 項" + (m.habit_summary ? "：" + m.habit_summary : "")
                      : "尚未寫入記憶"}
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function AdminPanel() {
  const [data, setData] = useState<Overview | null>(null);
  const [waitlist, setWaitlist] = useState<WaitlistData | null>(null);
  const [view, setView] = useState<"loading" | "login" | "ready">("loading");
  const [message, setMessage] = useState("");
  const [refreshingQuota, setRefreshingQuota] = useState(false);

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

  async function refreshQuotaNow() {
    setRefreshingQuota(true);
    try {
      const q = await api<ElevenLabsQuota>("/admin/elevenlabs-quota?refresh=true");
      setData((prev) => (prev ? { ...prev, elevenlabs_quota: q } : prev));
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      setRefreshingQuota(false);
    }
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
      <ElevenLabsQuotaBanner
        quota={data.elevenlabs_quota}
        onRefresh={() => void refreshQuotaNow()}
        refreshing={refreshingQuota}
      />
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

      <ManualPassIssuer />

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
