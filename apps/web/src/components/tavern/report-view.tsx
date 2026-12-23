"use client";

import { useState } from "react";
import { api, errorText, type Order, type Report } from "@/lib/api";
import { DualVoiceButtons } from "../dual-voice-buttons";
import { PersonaPicker } from "../persona-picker";
import { readPersona } from "@/lib/persona";
import { CopyButton } from "./copy-button";

export function PreviewCard({ preview }: { preview: Order["preview"] }) {
  const clueCount = preview.hidden_clue_count ?? 3;
  return (
    <section className="glass rounded-3xl p-6 sm:p-8" aria-labelledby="preview-title">
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <div>
          <p className="text-sm text-whisky">免費初探診斷</p>
          <h2 id="preview-title" className="mt-1 font-display text-3xl font-semibold">
            關係溫度 {preview.relationship_temperature}°
          </h2>
        </div>
        <div className="flex flex-wrap gap-2">
          {preview.emotion_tags.map((tag) => (
            <span key={tag} className="rounded-full bg-whisky/15 px-3.5 py-1 text-sm text-whisky">
              {tag}
            </span>
          ))}
        </div>
      </div>

      <div className="mt-4 h-2 rounded-full bg-white/10">
        <div
          className="h-full rounded-full bg-gradient-to-r from-whisky to-amber"
          style={{ width: preview.relationship_temperature + "%" }}
        />
      </div>

      <p className="mt-6 text-lg leading-relaxed text-cream">{preview.diagnosis}</p>

      {preview.power_dynamic && (
        <div className="mt-4 rounded-2xl border border-whisky/30 bg-black/30 p-4">
          <p className="text-xs font-semibold tracking-wider text-whisky">權力高低位與退縮訊號</p>
          <p className="mt-1.5 text-sm leading-relaxed text-cream/95">{preview.power_dynamic}</p>
        </div>
      )}

      {preview.fatal_minefield ? (
        <div className="mt-4 rounded-2xl border border-amber/50 bg-amber/10 p-4">
          <p className="text-sm font-semibold leading-relaxed text-amber">{preview.fatal_minefield}</p>
        </div>
      ) : (
        <div className="mt-5 rounded-2xl border border-amber/35 bg-amber/10 p-4">
          <p className="text-sm font-semibold text-amber">
            偵測到 {clueCount} 個隱藏情緒訊號與潛在踩雷風險（解鎖查看避雷回法）
          </p>
          {preview.teaser_hook && preview.teaser_hook !== preview.diagnosis && (
            <p className="mt-1.5 text-sm leading-relaxed text-cream/90">{preview.teaser_hook}</p>
          )}
        </div>
      )}

      {preview.has_compatibility_bonus && (
        <p className="mt-3 text-sm text-whisky">
          ★ 已偵測到你填寫的星座／生日，解鎖完整報告將一併附贈「雙方性格契合度與最佳傳訊破冰時段建議」。
        </p>
      )}
      {preview.safety_notice && (
        <div className="mt-5 rounded-2xl border border-red-400/50 bg-red-500/10 p-4 text-red-100" role="alert">
          <p className="font-semibold">安全提醒</p>
          <p className="mt-1 text-sm">{preview.safety_notice}</p>
        </div>
      )}
    </section>
  );
}

const DEFAULT_LOCKED_REPLIES = [
  {
    style: "溫柔推進",
    prefix: "聽起來你最近",
    masked_tail: "這段關鍵收尾與節奏轉折已鎖定，解鎖完整報告後立即顯示可直接複製的高情商原文",
  },
  {
    style: "欲擒故縱",
    prefix: "好喔那我先幫",
    masked_tail: "這段留白反問與拉回主導權的關鍵句已鎖定，解鎖後可查看完整內容與最佳傳送時機",
  },
  {
    style: "幽默台階",
    prefix: "這句話我先幫",
    masked_tail: "這段化解尷尬又保留退路的幽默台階已鎖定，解鎖後立即取得完整回訊與背後解析",
  },
];

const WAVE_BARS = [28, 52, 40, 74, 60, 88, 45, 70, 92, 54, 66, 38, 80, 58, 46, 72, 62, 36, 50, 42];

export function LockedPreview({
  sections,
  replyPreviews,
}: {
  sections: string[];
  replyPreviews?: Order["preview"]["reply_previews"];
}) {
  const cards = replyPreviews && replyPreviews.length > 0 ? replyPreviews : DEFAULT_LOCKED_REPLIES;
  return (
    <section className="space-y-6" aria-labelledby="locked-title">
      <div className="glass rounded-3xl border-amber/35 p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-semibold tracking-[0.18em] text-amber">LOCKED PREVIEW・答案就在眼前</p>
            <h2 id="locked-title" className="mt-1 font-display text-2xl font-semibold">
              已為你擬好 3 組高情商回訊草稿
            </h2>
          </div>
          <span className="rounded-full border border-amber/40 bg-amber/15 px-3 py-1 text-xs font-semibold text-amber">
            🔒 解鎖後一鍵複製
          </span>
        </div>

        <div className="mt-5 grid gap-4">
          {cards.map((item) => (
            <article
              key={item.style}
              className="relative overflow-hidden rounded-2xl border border-whisky/25 bg-black/35 p-5"
            >
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-whisky">{item.style}</h3>
                <span className="rounded-full bg-white/10 px-2.5 py-0.5 text-xs text-mist">🔒 已鎖定</span>
              </div>
              <p className="mt-3 text-base leading-relaxed">
                <span className="font-medium text-cream">{item.prefix}</span>
                <span
                  aria-hidden="true"
                  className="pointer-events-none ml-0.5 select-none text-cream/80 blur-[5px]"
                >
                  {item.masked_tail}
                </span>
              </p>
              <p className="mt-3 text-xs text-mist">
                解鎖完整報告後可查看完整回訊、背後原理與最佳傳送時機
              </p>
            </article>
          ))}
        </div>
      </div>

      <div className="glass rounded-3xl border-whisky/30 p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-semibold tracking-[0.18em] text-whisky">VOICE BRIEFING・深夜調酒師親聲拆解</p>
            <h3 className="mt-1 font-display text-2xl font-semibold">45 秒專屬語音錦囊播放器</h3>
          </div>
          <span className="rounded-full bg-white/10 px-3 py-1 text-xs text-mist">🔒 00:45 已備妥</span>
        </div>

        <div className="mt-5 flex flex-col gap-4 rounded-2xl border border-whisky/20 bg-black/40 p-4 sm:flex-row sm:items-center">
          <div className="flex size-12 shrink-0 items-center justify-center rounded-full border border-amber/40 bg-amber/15 text-lg text-amber">
            🔒
          </div>
          <div className="flex-1">
            <div className="flex h-10 items-center gap-1.5" aria-hidden="true">
              {WAVE_BARS.map((height, idx) => (
                <span
                  key={idx}
                  className="w-1.5 rounded-full bg-gradient-to-t from-whisky/40 to-amber/75 opacity-70"
                  style={{ height: height + "%" }}
                />
              ))}
            </div>
            <div className="mt-1.5 flex items-center justify-between text-xs text-mist">
              <span>為這段對話量身錄製的專屬建議（付款後立即解鎖下載 MP3）</span>
              <span>00:45</span>
            </div>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber/25 bg-amber/[0.06] px-4 py-3">
          <p className="text-sm text-cream/90">想先感受調酒師的聲音？男聲範例試聽／女聲範例試聽：</p>
          <DualVoiceButtons compact />
        </div>
        <div className="mt-4">
          <PersonaPicker compact title="解鎖後專屬語音由誰錄製：男調酒師聲線／女調酒師聲線" />
        </div>

        {sections.length > 0 && (
          <div className="mt-5 border-t border-whisky/15 pt-4">
            <p className="text-xs font-semibold text-mist">完整報告還包含以下 70% 深度內容：</p>
            <ul className="mt-2 flex flex-wrap gap-2 text-xs text-cream/85">
              {sections.map((section) => (
                <li key={section} className="rounded-full bg-white/5 px-3 py-1">
                  ✓ {section}
                </li>
              ))}
            </ul>
          </div>
        )}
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
      const gender = readPersona();
      setUrl(
        (await api<{ audio_url: string }>(`/orders/${orderNo}/tts?voice_gender=${gender}`, { method: "POST" }, token))
          .audio_url,
      );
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
        <div className="mt-4">
          <PersonaPicker compact title="專屬語音錄製聲線：磁性男聲／微醺女聲" />
        </div>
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


