"use client";

import { useState } from "react";
import { api, errorText, type Order, type Report } from "@/lib/api";
import { CopyButton } from "./copy-button";

export function PreviewCard({ preview }: { preview: Order["preview"] }) {
  const {
    relationship_temperature: temperature,
    emotion_tags: tags,
    diagnosis,
    hidden_clue_count: clueCount = 3,
    teaser_hook: teaserHook,
    has_compatibility_bonus: hasCompatBonus,
    safety_notice: safety,
  } = preview;
  return (
    <section className="glass rounded-3xl p-6 sm:p-8" aria-labelledby="preview-title">
      <h1 id="preview-title" className="font-display text-2xl font-semibold">
        潛台詞初探
      </h1>
      <div className="mt-6 flex items-baseline justify-between">
        <span className="text-mist">關係溫度</span>
        <span className="font-display text-5xl font-semibold text-amber">{temperature}°</span>
      </div>
      <div
        className="mt-3 h-2.5 overflow-hidden rounded-full bg-white/10"
        role="meter"
        aria-label="關係溫度"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={temperature}
      >
        <div
          className="h-full rounded-full bg-gradient-to-r from-[#6b7fa8] via-whisky to-amber"
          style={{ width: `${temperature}%` }}
        />
      </div>
      <ul className="mt-6 flex flex-wrap gap-2" aria-label="核心情緒">
        {tags.map((tag) => (
          <li key={tag} className="rounded-full bg-whisky/15 px-4 py-1.5 text-whisky">
            {tag}
          </li>
        ))}
      </ul>
      <div className="mt-6 rounded-2xl border border-amber/40 bg-amber/10 p-4 sm:p-5">
        <p className="font-semibold text-amber">
          偵測到 {clueCount} 個隱藏情緒訊號／潛在踩雷風險（解鎖查看完整避雷指南與 3 組高情商可直接複製回訊）
        </p>
        <p className="mt-2 text-sm leading-relaxed text-cream/90">{teaserHook || diagnosis}</p>
      </div>
      {hasCompatBonus && (
        <p className="mt-4 rounded-2xl border border-whisky/30 bg-whisky/10 px-4 py-3 text-sm text-whisky">
          已為你生成「雙方性格契合度與最佳傳訊破冰時段建議」加值區塊，解鎖完整報告即可查看。
        </p>
      )}
      {safety && (
        <p className="mt-6 rounded-2xl border border-red-300/40 bg-red-500/10 p-4 text-red-100">{safety}</p>
      )}
    </section>
  );
}

/** 只顯示佔位橫條：真實內容在付款確認前不會傳到瀏覽器。 */
export function LockedPreview({ sections }: { sections: string[] }) {
  return (
    <section className="relative overflow-hidden rounded-3xl border border-whisky/15" aria-labelledby="locked-title">
      <div className="space-y-7 p-6 blur-[7px] select-none sm:p-8" aria-hidden="true">
        {["w-11/12", "w-4/5", "w-10/12"].map((width) => (
          <div key={width} className="space-y-3">
            <div className="h-5 w-32 rounded bg-amber/50" />
            <div className="h-3.5 rounded bg-cream/25" />
            <div className={`h-3.5 rounded bg-cream/25 ${width}`} />
            <div className="h-3.5 w-2/3 rounded bg-cream/20" />
          </div>
        ))}
      </div>
      <div className="absolute inset-0 flex flex-col items-center justify-center bg-ink/45 px-6 text-center">
        <h2 id="locked-title" className="font-display text-2xl font-semibold">
          還有 70% 的內容等你解鎖
        </h2>
        <ul className="mt-4 space-y-1 text-cream/90">
          {sections.map((section) => (
            <li key={section}>{section}</li>
          ))}
        </ul>
      </div>
    </section>
  );
}

const signals = {
  GREEN: { label: "綠燈，可以往前", color: "bg-emerald-400", text: "text-emerald-300" },
  YELLOW: { label: "黃燈，放慢觀察", color: "bg-amber", text: "text-amber" },
  RED: { label: "紅燈，先停下來", color: "bg-red-400", text: "text-red-300" },
};

function VoicePlayer({ orderNo, token }: { orderNo: string; token: string }) {
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function prepare() {
    setBusy(true);
    setError("");
    try {
      setUrl((await api<{ audio_url: string }>(`/orders/${orderNo}/tts`, { method: "POST" }, token)).audio_url);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-5">
      {url ? (
        <div className="flex flex-col gap-4 rounded-2xl border border-whisky/20 bg-black/35 p-4 backdrop-blur sm:flex-row sm:items-center">
          <audio
            controls
            autoPlay
            preload="auto"
            src={url}
            className="w-full"
            onError={() => {
              setUrl("");
              setError("語音連結已更新，請再按一次播放");
            }}
          />
          <a href={`${url}&download=true`} className="btn-ghost shrink-0 text-sm">
            下載 MP3
          </a>
        </div>
      ) : (
        <button type="button" onClick={() => void prepare()} disabled={busy} className="btn-primary">
          {busy ? "調酒師正在錄音…" : "播放語音錦囊"}
        </button>
      )}
      {error && (
        <p role="alert" className="mt-3 text-red-200">
          {error}
        </p>
      )}
    </div>
  );
}

export function ReportView({ order, report, token }: { order: Order; report: Report; token: string }) {
  const signal = signals[report.signal];
  return (
    <div className="space-y-12">
      {order.pass && (
        <section className="rounded-3xl border border-amber/50 bg-amber/10 p-6 sm:p-8">
          <h2 className="font-display text-xl font-semibold">你的 7 日通行證</h2>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <code className="font-sans text-lg font-semibold tracking-wide break-all text-amber">{order.pass.code}</code>
            <CopyButton text={order.pass.code} label="複製代碼" />
          </div>
          <p className="mt-3 text-sm text-cream/80">
            有效至 {new Date(order.pass.expires_at).toLocaleString("zh-TW", { dateStyle: "long", timeStyle: "short" })}
            ，每日 {order.pass.daily_limit} 次。請先存下代碼，下次上傳截圖時填入即可。
          </p>
        </section>
      )}

      <section aria-labelledby="overview">
        <h2 id="overview" className="font-display text-2xl font-semibold">
          深度底牌
        </h2>
        <p className="mt-4 text-lg leading-loose">{report.overview}</p>
        <ul className="mt-8 space-y-7">
          {report.subtext_cards.map((card) => (
            <li key={card.quote}>
              <p className="w-fit rounded-2xl rounded-bl-sm bg-white/10 px-4 py-2">{card.quote}</p>
              <p className="mt-3 text-sm text-mist">字面上：{card.surface}</p>
              <p className="mt-1">{card.subtext}</p>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="concerns">
        <h2 id="concerns" className="font-display text-2xl font-semibold">
          對方可能的顧慮
        </h2>
        <ul className="mt-4 divide-y divide-whisky/15 border-y border-whisky/15">
          {report.true_concerns.map((concern) => (
            <li key={concern} className="py-4">
              {concern}
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="signal" className="glass rounded-3xl p-6 sm:p-8">
        <h2 id="signal" className={`flex items-center gap-3 font-display text-2xl font-semibold ${signal.text}`}>
          <span className={`size-4 rounded-full ${signal.color}`} aria-hidden="true" />
          {signal.label}
        </h2>
        <p className="mt-4">{report.signal_reason}</p>
      </section>

      <section aria-labelledby="replies">
        <h2 id="replies" className="font-display text-2xl font-semibold">
          下一句，可以這樣回
        </h2>
        <div className="mt-5 space-y-4">
          {report.replies.map((reply) => (
            <article key={reply.style} className="glass rounded-3xl p-6">
              <div className="flex items-center justify-between gap-3">
                <h3 className="font-semibold text-whisky">{reply.style}</h3>
                <CopyButton text={reply.message} />
              </div>
              <p className="mt-3 text-lg">{reply.message}</p>
              <p className="mt-4 text-sm text-mist">為什麼有效：{reply.reason}</p>
              <p className="mt-1 text-sm text-mist">建議時機：{reply.timing}</p>
            </article>
          ))}
        </div>
      </section>

      {report.compatibility_insight && (
        <section aria-labelledby="compatibility" className="glass rounded-3xl border-amber/35 p-6 sm:p-8">
          <h2 id="compatibility" className="font-display text-2xl font-semibold text-amber">
            雙方性格契合度與最佳傳訊破冰時段建議
          </h2>
          <p className="mt-4 text-lg leading-loose">{report.compatibility_insight}</p>
        </section>
      )}

      <section aria-labelledby="voice" className="glass rounded-3xl p-6 sm:p-8">
        <h2 id="voice" className="font-display text-2xl font-semibold">
          45 秒語音錦囊
        </h2>
        <p className="mt-2 text-mist">戴上耳機，聽深夜調酒師對你說幾句話。</p>
        <VoicePlayer orderNo={order.order_no} token={token} />
        <details className="mt-6">
          <summary className="text-whisky">看文字版</summary>
          <p className="mt-3 leading-loose">{report.voice_script}</p>
        </details>
      </section>

      <p className="text-sm text-mist">
        本報告由微光酒館依截圖內容深度解讀，僅供溝通參考，不代表對方真實想法，亦非醫療、心理諮商或法律意見。
      </p>
    </div>
  );
}

