"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, errorText } from "@/lib/api";

const QUICK_FAQS = [
  {
    q: "付款怎麼確認開通？",
    a: "本站採用藍新金流（NewebPay）第三方安全支付（信用卡／ATM 虛擬帳號／超商代碼），系統自動對帳即時開通，付款成功後立即於網頁解鎖。",
  },
  {
    q: "NT$599 七日通行證怎麼算退費？",
    a: "NT$599 七日通行證的通行碼未啟用前 7 日內可申請全額退費；啟用後依未到期天數比例計算退費。單次 NT$199 方案交付後不適用 7 日無條件退貨。",
  },
  {
    q: "微醺包廂怎麼玩？可以講電話嗎？",
    a: "推開暗門進包廂後即可免費文字試聊 5 句（第 3 句送貼耳短語音），也能直接按右上角「📞 語音通話」體驗深夜講電話！",
  },
  {
    q: "我的對話和隱私安全嗎？",
    a: "您分享的內容僅供當次陪伴服務使用，系統不會公開您的私密對話，原圖不存入資料庫並於 24 小時內自動清除。",
  },
  {
    q: "怎麼聯絡真人客服？",
    a: "客服信箱 t0927002793@gmail.com、客服電話 0972876695，服務時間每日 10:00–22:00（來信請附上訂單編號）。",
  },
];

type Msg = { role: "user" | "assistant"; content: string };

export function SupportWidget() {
  const [hiddenForCall, setHiddenForCall] = useState(false);

  useEffect(() => {
    const sync = () => {
      const active = document.body.dataset.voiceCallOpen === "true";
      setHiddenForCall(active);
      if (active) setOpen(false);
    };
    sync();
    const onState = (ev: Event) => {
      const detail = (ev as CustomEvent<{ open?: boolean }>).detail;
      const active = Boolean(detail?.open);
      setHiddenForCall(active);
      if (active) setOpen(false);
    };
    window.addEventListener("glimmer:voice-call-state", onState);
    return () => window.removeEventListener("glimmer:voice-call-state", onState);
  }, []);
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [remaining, setRemaining] = useState<number | null>(null);
  const [messages, setMessages] = useState<Msg[]>([
    { role: "assistant", content: "嗨！我是微光酒館客服小幫手，點下方常見問題可一鍵秒回，或直接輸入想問的事。" },
  ]);

  function pickFaq(item: { q: string; a: string }) {
    setMessages((prev) => [...prev, { role: 'user', content: item.q }, { role: 'assistant', content: item.a }]);
  }

  async function ask(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    const history = messages.slice(-6);
    setMessages((prev) => [...prev, { role: 'user', content: text }]);
    setInput('');
    setBusy(true);
    try {
      const res = await api<{ reply: string; remaining_today: number; daily_limit: number }>("/support/chat", {
        method: "POST",
        body: JSON.stringify({ message: text, history }),
      });
      setMessages((prev) => [...prev, { role: 'assistant', content: res.reply }]);
      setRemaining(res.remaining_today);
    } catch (reason) {
      setMessages((prev) => [...prev, { role: 'assistant', content: errorText(reason) }]);
    } finally {
      setBusy(false);
    }
  }

  if (hiddenForCall) return null;

  return (
    <div className="fixed right-4 bottom-4 z-50 flex flex-col items-end sm:right-6 sm:bottom-6">
      {open && (
        <section
          aria-label="客服小幫手"
          className="mb-3 flex w-[min(22rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-3xl border border-whisky/30 bg-[#12121a]/95 shadow-2xl backdrop-blur-xl"
        >
          <header className="flex items-center justify-between border-b border-whisky/15 px-4 py-3">
            <div>
              <p className="font-display text-sm font-semibold text-amber">微光客服小幫手</p>
              <p className="text-[11px] text-mist">
                {remaining !== null ? `今日文字提問剩餘 ${remaining} 則` : '常見問題秒回 ＋ AI 客服'}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-lg px-2 py-1 text-xs text-mist hover:bg-white/10 hover:text-cream"
              aria-label="收合客服小幫手"
            >
              ✕
            </button>
          </header>

          <div className="max-h-64 space-y-2.5 overflow-y-auto px-4 py-3 text-xs leading-relaxed">
            {messages.map((m, i) => (
              <div
                key={i}
                className={"flex " + (m.role === "user" ? "justify-end" : "justify-start")}
              >
                <p
                  className={
                    "max-w-[85%] whitespace-pre-line rounded-2xl px-3 py-2 " +
                    (m.role === "user" ? "bg-whisky/30 text-cream" : "bg-white/10 text-cream/90")
                  }
                >
                  {m.content}
                </p>
              </div>
            ))}
            {busy && <p className="text-mist">小幫手正在查詢…</p>}
          </div>

          <div className="flex flex-wrap gap-1.5 border-t border-whisky/10 px-3 py-2.5">
            {QUICK_FAQS.map((item) => (
              <button
                key={item.q}
                type="button"
                onClick={() => pickFaq(item)}
                className="rounded-full border border-whisky/25 bg-whisky/10 px-2.5 py-1 text-[11px] text-whisky hover:border-amber hover:text-amber"
              >
                {item.q}
              </button>
            ))}
          </div>

          <form onSubmit={ask} className="flex gap-2 border-t border-whisky/15 p-3">
            <input
              className="field py-2 text-xs"
              maxLength={300}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="輸入其他問題…"
              disabled={busy}
            />
            <button type="submit" disabled={busy || !input.trim()} className="btn-primary px-3 py-2 text-xs">
              送出
            </button>
          </form>
        </section>
      )}

      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-2 rounded-full border border-amber/50 bg-[#171622]/95 px-4 py-2.5 text-sm font-medium text-amber shadow-xl backdrop-blur hover:bg-amber hover:text-ink"
        aria-expanded={open}
      >
        <span aria-hidden="true">💬</span>
        <span>{open ? "收合客服" : "客服小幫手"}</span>
      </button>
    </div>
  );
}
