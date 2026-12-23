"use client";

import { useEffect, useRef, useState } from "react";

type VoiceSample = {
  id: string;
  code: string;
  name: string;
  voiceId: string;
  model: string;
  stability: string;
  durationSec: string;
  styleTag: string;
  note: string;
  url: string;
};

const FEMALE_SAMPLES: VoiceSample[] = [
  {
    id: "f-a1",
    code: "候選 A1",
    name: "Shusita（Creative 高情緒喘息）",
    voiceId: "iCrb0E1mQG2baVhfLIGF",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "19.8 秒",
    styleTag: "電台女聲 × 極致喘息檔位",
    note: "與現有線上 A2 同聲線，降為 stability 0.0 對照換氣與微醺張力。",
    url: "/audio/voice-lab/female_A1_shusita_v3_s00_creative.mp3",
  },
  {
    id: "f-a2",
    code: "候選 A2（現行線上）",
    name: "Shusita（Natural 現行檔位）",
    voiceId: "iCrb0E1mQG2baVhfLIGF",
    model: "eleven_v3",
    stability: "0.5 (Natural)",
    durationSec: "18.5 秒",
    styleTag: "目前首頁上線基準組",
    note: "現行上線版本，供盲測比較穩定度與播客感。",
    url: "/audio/voice-lab/female_A2_shusita_v3_s05_natural.mp3",
  },
  {
    id: "f-b",
    code: "候選 B",
    name: "Jane（低沉微醺御姐）",
    voiceId: "0Aj540a9UWvQPWdx9Zq4",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "20.7 秒",
    styleTag: "低沉慵懶・慢節奏御姐",
    note: "低音沉穩、貼耳慵懶，帶成熟酒館女主人氛圍。",
    url: "/audio/voice-lab/female_B_jane_v3_s00_creative.mp3",
  },
  {
    id: "f-c1",
    code: "候選 C1",
    name: "Nydia（甜軟溫柔台灣女聲）",
    voiceId: "92woP8p2Xhz1bZO9vExr",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "22.5 秒",
    styleTag: "甜軟溫柔・年輕台灣口音",
    note: "Sweet & Warm Taiwanese Mandarin，撒嬌尾音偏柔和。",
    url: "/audio/voice-lab/female_C1_nydia_v3_s00_creative.mp3",
  },
  {
    id: "f-c2",
    code: "候選 C2",
    name: "Komin（軟糯年輕台灣女聲）",
    voiceId: "OGk6WAZNOXIP8uyzgUOE",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "23.2 秒",
    styleTag: "Soft & Young・鄰家軟糯感",
    note: "自然日常台灣年輕女聲，口氣柔軟帶輕聲細語感。",
    url: "/audio/voice-lab/female_C2_komin_v3_s00_creative.mp3",
  },
];

const MALE_SAMPLES: VoiceSample[] = [
  {
    id: "m-a1",
    code: "候選 A1",
    name: "Akun（Creative 強呼吸嘆氣）",
    voiceId: "E8c1bekb52tdh7tvpKVK",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "22.4 秒",
    styleTag: "低沉磁性 × 強呼吸嘆氣感",
    note: "與現行線上 A2 同聲線，改為 stability 0.0 放大氣音與輕笑情緒。",
    url: "/audio/voice-lab/male_A1_akun_v3_s00_creative.mp3",
  },
  {
    id: "m-a2",
    code: "候選 A2（現行線上）",
    name: "Akun（Natural 現行檔位）",
    voiceId: "E8c1bekb52tdh7tvpKVK",
    model: "eleven_v3",
    stability: "0.5 (Natural)",
    durationSec: "22.8 秒",
    styleTag: "目前首頁上線基準組",
    note: "現行上線版本，穩健磁性熟男口吻。",
    url: "/audio/voice-lab/male_A2_akun_v3_s05_natural.mp3",
  },
  {
    id: "m-b",
    code: "候選 B",
    name: "AMeng（台灣熟男對照組）",
    voiceId: "6nHtrY0bdH4FDasnUelr",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "21.7 秒",
    styleTag: "台灣男聲・自然聊天感",
    note: "台灣口音男聲對照組，比較貼耳磁性與真實聊天張力。",
    url: "/audio/voice-lab/male_B_ameng_v3_s00_creative.mp3",
  },
];

function SampleGrid({
  title,
  subtitle,
  samples,
  activeId,
  onToggle,
}: {
  title: string;
  subtitle: string;
  samples: VoiceSample[];
  activeId: string | null;
  onToggle: (sample: VoiceSample) => void;
}) {
  return (
    <section className="mt-8">
      <h2 className="font-display text-2xl font-semibold text-amber">{title}</h2>
      <p className="mt-1 text-sm text-mist">{subtitle}</p>
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {samples.map((s) => {
          const playing = activeId === s.id;
          return (
            <div
              key={s.id}
              className={`rounded-2xl border p-5 transition ${
                playing
                  ? "border-amber bg-amber/10 shadow-lg shadow-amber/10"
                  : "border-whisky/25 bg-black/25 hover:border-amber/50"
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <span className="inline-block rounded-full border border-amber/40 bg-amber/15 px-2.5 py-0.5 text-xs font-medium text-amber">
                    {s.code}
                  </span>
                  <h3 className="mt-2 font-display text-lg font-semibold text-cream">{s.name}</h3>
                  <p className="mt-0.5 text-xs text-amber/90">{s.styleTag}</p>
                </div>
                <button
                  type="button"
                  onClick={() => onToggle(s)}
                  className={playing ? "btn-primary shrink-0 px-4 py-2 text-sm" : "btn-ghost shrink-0 px-4 py-2 text-sm"}
                >
                  {playing ? "⏹ 停止" : "▶ 播放"}
                </button>
              </div>
              <p className="mt-3 text-sm text-mist">{s.note}</p>
              <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-whisky/15 pt-3 text-xs text-mist">
                <div>
                  <dt className="text-mist/70">Voice ID</dt>
                  <dd className="font-mono text-cream">{s.voiceId}</dd>
                </div>
                <div>
                  <dt className="text-mist/70">模型 / Stability / 秒數</dt>
                  <dd className="text-cream">
                    {s.model} · {s.stability} · {s.durationSec}
                  </dd>
                </div>
              </dl>
              <div className="mt-3 flex items-center justify-end">
                <a href={s.url} download className="text-xs text-amber/80 underline hover:text-amber">
                  下載原檔 MP3
                </a>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function VoiceLabClient() {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [activeId, setActiveId] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
    };
  }, []);

  function togglePlay(sample: VoiceSample) {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (activeId === sample.id) {
      setActiveId(null);
      return;
    }
    const audio = new Audio(sample.url);
    audioRef.current = audio;
    setActiveId(sample.id);
    audio.onended = () => setActiveId(null);
    audio.onerror = () => setActiveId(null);
    void audio.play().catch(() => setActiveId(null));
  }

  return (
    <div className="mx-auto max-w-5xl px-5 py-10">
      <div className="rounded-3xl border border-amber/30 bg-black/30 p-6">
        <p className="text-xs uppercase tracking-widest text-amber">Internal Voice Audition · Noindex</p>
        <h1 className="mt-1 font-display text-3xl font-semibold text-cream">台灣真人聲線 × 呼吸感海選盲測室</h1>
        <p className="mt-2 text-sm text-mist">
          同組全部使用完全一致的台灣深夜私密台詞與 ElevenLabs <code className="text-cream">eleven_v3</code> 引擎錄製，點擊即可互斥切換播放比較。
        </p>
      </div>

      <SampleGrid
        title="🍸 女閨密組（5 支對照）"
        subtitle="統一台詞：台灣撒嬌軟尾音＋[sighs] / [chuckles] 換氣輕笑，比較 stability 0.0 與 0.5 及四位台灣女聲。"
        samples={FEMALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />

      <SampleGrid
        title="🥃 男閨密組（3 支對照）"
        subtitle="統一台詞：熟男貼耳低語＋[sighs] / [chuckles] 鬆弛笑意，比較 Akun 兩檔位與 AMeng。"
        samples={MALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />
    </div>
  );
}
