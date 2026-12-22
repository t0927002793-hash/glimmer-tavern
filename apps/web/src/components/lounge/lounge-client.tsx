"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError, errorText } from "@/lib/api";

type RoleId = "bartender" | "listener" | "crush_sim";

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  audioUrl?: string | null;
  isThirdVoiceGift?: boolean;
};

type LoungeStatus = {
  free_limit: number;
  used_count: number;
  remaining_free: number;
};

type LoungeChatResponse = {
  reply: string;
  role: RoleId;
  message_index: number;
  free_limit: number;
  remaining_free: number | null;
  unlocked_by_pass: boolean;
  audio_url: string | null;
  paywall_required: boolean;
};

const ROLES: { id: RoleId; badge: string; name: string; subtitle: string; greeting: string; placeholder: string }[] = [
  {
    id: "bartender",
    badge: "防暈船犀利拆解",
    name: "毒舌清醒男酒保",
    subtitle: "一針見血幫你踩煞車，不再為已讀亂腦補",
    greeting: "坐吧，手機先扣在桌上。說說看，對方又回了哪句讓你半夜睡不著的敷衍話？",
    placeholder: "例如：他三天沒回我，剛剛突然傳「在幹嘛」，我該回嗎？",
  },
  {
    id: "listener",
    badge: "深夜情緒陪伴",
    name: "溫柔傾聽女調酒師",
    subtitle: "穩穩接住你的委屈、焦慮與想念，慢慢陪你理清心意",
    greeting: "今晚辛苦了，這盞微光留給你。不用急著堅強，想說什麼都可以慢慢跟我聊。",
    placeholder: "例如：我其實知道他很忙，但每次等訊息還是覺得好孤單…",
  },
  {
    id: "crush_sim",
    badge: "語氣分身對練",
    name: "曖昧對象分身演練",
    subtitle: "貼上對方說過的話，模擬對方語氣陪你預演下一句怎麼回",
    greeting: "先在上方貼幾句對方平常講話的樣子，再輸入你打算傳的訊息，我模擬對方口吻陪你對練！",
    placeholder: "輸入你打算傳給對方的下一句話…",
  },
];

const PASS_STORAGE_KEY = "glimmer_lounge_pass_code";

export function LoungeClient() {
  const searchParams = useSearchParams();
  const initialRoleParam = searchParams.get('role');
  const initialRole: RoleId = initialRoleParam === "listener" || initialRoleParam === "crush_sim" ? initialRoleParam : "bartender";

  const [activeRole, setActiveRole] = useState<RoleId>(initialRole);
  const [targetSample, setTargetSample] = useState('');
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [freeLimit, setFreeLimit] = useState(5);
  const [remainingFree, setRemainingFree] = useState<number | null>(5);
  const [passCode, setPassCode] = useState('');
  const [passInput, setPassInput] = useState('');
  const [passNotice, setPassNotice] = useState('');
  const [showPaywall, setShowPaywall] = useState(false);
  const [threads, setThreads] = useState<Record<RoleId, Message[]>>({
    bartender: [{ id: "g-b", role: "assistant", content: ROLES[0].greeting }],
    listener: [{ id: "g-l", role: "assistant", content: ROLES[1].greeting }],
    crush_sim: [{ id: "g-c", role: "assistant", content: ROLES[2].greeting }],
  });
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(PASS_STORAGE_KEY);
      if (saved) {
        setPassCode(saved);
        setPassInput(saved);
      }
    } catch {
      // ignore storage errors
    }
    void api<LoungeStatus>('/lounge/status')
      .then((res) => {
        setFreeLimit(res.free_limit);
        setRemainingFree(res.remaining_free);
        if (res.remaining_free <= 0) setShowPaywall(true);
      })
      .catch(() => {});
  }, []);

  const roleMeta = ROLES.find((r) => r.id === activeRole) ?? ROLES[0];
  const messages = threads[activeRole];

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages.length, activeRole]);

  async function handleVerifyPass(e: FormEvent) {
    e.preventDefault();
    const trimmed = passInput.trim().toUpperCase();
    if (!trimmed) return;
    setPassNotice('');
    setError('');
    try {
      const res = await api<{ valid: boolean; code: string; expires_at: string }>("/lounge/verify-pass", {
        method: "POST",
        body: JSON.stringify({ pass_code: trimmed }),
      });
      setPassCode(res.code);
      setShowPaywall(false);
      setPassNotice("7 日通行證已解鎖，現在可無限暢聊微醺包廂！");
      try {
        window.localStorage.setItem(PASS_STORAGE_KEY, res.code);
      } catch {}
    } catch (reason) {
      setPassNotice(errorText(reason));
    }
  }

  async function sendMessage(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setError('');
    const userMsg: Message = { id: "u-" + Date.now(), role: "user", content: text };
    const historyPayload = messages.slice(1).map((m) => ({ role: m.role, content: m.content }));
    setThreads((prev) => ({ ...prev, [activeRole]: [...prev[activeRole], userMsg] }));
    setInput('');
    setBusy(true);
    try {
      const res = await api<LoungeChatResponse>("/lounge/chat", {
        method: "POST",
        body: JSON.stringify({
          role: activeRole,
          message: text,
          history: historyPayload,
          target_sample: activeRole === "crush_sim" ? targetSample : "",
          pass_code: passCode,
        }),
      });
      const botMsg: Message = {
        id: "a-" + Date.now(),
        role: "assistant",
        content: res.reply,
        audioUrl: res.audio_url,
        isThirdVoiceGift: Boolean(res.audio_url),
      };
      setThreads((prev) => ({ ...prev, [activeRole]: [...prev[activeRole], botMsg] }));
      setFreeLimit(res.free_limit);
      setRemainingFree(res.remaining_free);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 402) {
        setRemainingFree(0);
        setShowPaywall(true);
      } else {
        setError(errorText(reason));
      }
      setThreads((prev) => ({ ...prev, [activeRole]: prev[activeRole].slice(0, -1) }));
      setInput(text);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-5xl px-5 pt-10 pb-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs tracking-[0.2em] text-amber">GLIMMER LOUNGE・一對一情境陪聊與對話演練</p>
          <h1 className="mt-2 font-display text-3xl font-semibold sm:text-4xl">微醺包廂</h1>
          <p className="mt-2 inline-block rounded-xl border border-whisky/30 bg-whisky/10 px-3.5 py-1.5 text-xs text-cream/90 sm:text-sm">
            AI 虛擬角色溝通演練與數位情境陪伴服務（非真人隨機交友配對）
          </p>
        </div>
        <div className="rounded-2xl border border-amber/35 bg-amber/10 px-4 py-2.5 text-sm">
          {passCode ? (
            <span className="font-semibold text-amber">7 日通行證已解鎖・無限暢聊中</span>
          ) : (
            <span className="text-cream">
              今日免費試聊剩餘 <strong className="text-amber">{remainingFree ?? freeLimit}</strong> / {freeLimit} 句（第 3 句贈語音）
            </span>
          )}
        </div>
      </div>

      <div className="mt-7 grid gap-3 sm:grid-cols-3" role="tablist" aria-label="選擇駐店角色">
        {ROLES.map((role) => {
          const selected = role.id === activeRole;
          return (
            <button
              key={role.id}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => {
                setActiveRole(role.id);
                setError('');
              }}
              className={
                "rounded-2xl border p-4 text-left transition " +
                (selected
                  ? "border-amber bg-amber/15 shadow-lg shadow-amber/10"
                  : "border-whisky/20 bg-black/25 hover:border-whisky/50")
              }
            >
              <span className="text-xs text-whisky">{role.badge}</span>
              <p className="mt-1 font-display text-lg font-semibold text-cream">{role.name}</p>
              <p className="mt-1 text-xs leading-relaxed text-mist">{role.subtitle}</p>
            </button>
          );
        })}
      </div>

      {activeRole === "crush_sim" && (
        <div className="glass mt-5 rounded-2xl p-4 sm:p-5">
          <label className="block">
            <span className="block text-sm font-semibold text-amber">
              貼上對方說過的話／語氣範例（讓分身更貼近本人）
            </span>
            <textarea
              className="field mt-2 min-h-20 text-sm"
              maxLength={800}
              value={targetSample}
              onChange={(e) => setTargetSample(e.target.value)}
              placeholder="例如：哈哈最近真的超忙欸，週末看狀況再跟你說喔～"
            />
          </label>
        </div>
      )}

      <section className="glass mt-6 flex flex-col rounded-3xl p-4 sm:p-6" aria-label="包廂對話紀錄">
        <div className="max-h-[26rem] space-y-4 overflow-y-auto pr-1">
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={"flex flex-col " + (msg.role === "user" ? "items-end" : "items-start")}
            >
              <div
                className={
                  "max-w-[85%] whitespace-pre-line rounded-2xl px-4 py-3 text-sm leading-relaxed sm:text-base " +
                  (msg.role === "user"
                    ? "rounded-br-sm bg-whisky/30 text-cream"
                    : "rounded-bl-sm border border-whisky/15 bg-black/40 text-cream/95")
                }
              >
                {msg.role === "assistant" && (
                  <p className="mb-1 text-xs font-semibold text-amber">{roleMeta.name}</p>
                )}
                <p>{msg.content}</p>
                {msg.audioUrl && (
                  <div className="mt-3 rounded-xl border border-amber/30 bg-amber/10 p-3">
                    <p className="mb-2 text-xs font-semibold text-amber">第 3 句限定附贈・駐店角色語音體驗</p>
                    <audio controls preload="auto" src={msg.audioUrl} className="w-full" />
                  </div>
                )}
              </div>
            </div>
          ))}
          {busy && (
            <p className="text-sm text-mist">{roleMeta.name} 正在回覆中…</p>
          )}
          <div ref={bottomRef} />
        </div>

        {error && (
          <p role="alert" className="mt-3 rounded-xl border border-red-400/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-200">
            {error}
          </p>
        )}

        <form onSubmit={sendMessage} className="mt-4 flex gap-3 border-t border-whisky/15 pt-4">
          <input
            className="field flex-1"
            maxLength={500}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={roleMeta.placeholder}
            disabled={busy}
          />
          <button type="submit" disabled={busy || !input.trim()} className="btn-primary shrink-0">
            送出
          </button>
        </form>
      </section>

      {(showPaywall || (!passCode && remainingFree === 0)) && (
        <section className="mt-6 rounded-3xl border border-amber/60 bg-amber/10 p-6 sm:p-8" aria-labelledby="paywall-title">
          <p className="text-xs tracking-[0.2em] text-amber">UNLOCK・暢聊無上限</p>
          <h2 id="paywall-title" className="mt-2 font-display text-2xl font-semibold">
            今日 5 句免費試聊已用完，解鎖 NT$599 七日數位陪伴通行證
          </h2>
          <p className="mt-2 text-cream/90">
            一次升級即享：<strong>7 日內無限暢聊微醺包廂 ＋ 每日 10 次截圖深度分析與語音錦囊</strong>（新台幣含稅、不自動續扣）。
          </p>
          <div className="mt-5 flex flex-wrap items-center gap-4">
            <Link href="/app?plan=PASS_599" className="btn-primary">
              前往購買 NT$599 七日通行證
            </Link>
          </div>
          <form onSubmit={handleVerifyPass} className="mt-6 border-t border-amber/25 pt-5">
            <label className="block text-sm font-semibold text-cream">
              已有通行碼？點此輸入解鎖
            </label>
            <div className="mt-2 flex flex-wrap gap-3">
              <input
                className="field max-w-sm uppercase placeholder:normal-case"
                value={passInput}
                maxLength={40}
                onChange={(e) => setPassInput(e.target.value)}
                placeholder="GLIMMER-XXXX-XXXX-XXXX-XXXX"
              />
              <button type="submit" className="btn-ghost">
                驗證通行碼
              </button>
            </div>
            {passNotice && <p className='mt-2 text-sm text-amber'>{passNotice}</p>}
          </form>
        </section>
      )}

      {!showPaywall && !passCode && remainingFree !== 0 && (
        <details className="mt-5 rounded-2xl border border-whisky/15 bg-black/20 px-5 py-3.5 text-sm">
          <summary className="cursor-pointer font-medium text-whisky">已有 NT$599 七日通行碼？點此輸入解鎖無限暢聊</summary>
          <form onSubmit={handleVerifyPass} className="mt-3 flex flex-wrap gap-3">
            <input
              className="field max-w-sm uppercase placeholder:normal-case"
              value={passInput}
              maxLength={40}
              onChange={(e) => setPassInput(e.target.value)}
              placeholder="GLIMMER-XXXX-XXXX-XXXX-XXXX"
            />
            <button type="submit" className="btn-ghost">
              立即解鎖
            </button>
          </form>
          {passNotice && <p className='mt-2 text-sm text-amber'>{passNotice}</p>}
        </details>
      )}

      <p className="mt-8 text-center text-xs text-mist">
        本頁面為 AI 虛擬角色溝通演練與數位情境陪伴服務（非真人隨機交友配對），對話內容僅供溝通參考，非醫療、心理諮商或法律建議。
      </p>
    </div>
  );
}
