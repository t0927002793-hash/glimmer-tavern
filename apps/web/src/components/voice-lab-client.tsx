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

const R3_NATURAL_TW_FEMALE_SAMPLES: VoiceSample[] = [
  {
    id: "r3-f-katie-live",
    code: "🏆 候選 #1（已綁定上線 LIVE）",
    name: "Katie — 自然日常台灣女生朋友",
    voiceId: "2Ez8rB0zMaOCQPxh6sZj",
    model: "eleven_flash_v2_5",
    stability: "0.58 / style 0.0",
    durationSec: "約 10 秒",
    styleTag: "首音延遲 118ms・零夾子音・零公關腔・日常講電話感",
    note: "ElevenLabs Professional 台灣年輕女聲（casual / conversational），語氣自然放鬆像熟識女生朋友半夜講電話，已直接綁定為線上女聲與首頁 ?v=9 試聽檔。",
    url: "/audio/voice-lab/natural-tw/cand1_katie_live.mp3",
  },
  {
    id: "r3-f-komin-backup",
    code: "備選 #2",
    name: "Komin — 鄰家溫柔台灣年輕女聲",
    voiceId: "OGk6WAZNOXIP8uyzgUOE",
    model: "eleven_flash_v2_5",
    stability: "0.58 / style 0.0",
    durationSec: "約 8 秒",
    styleTag: "鄰家自然・微軟溫柔・無做作氣音",
    note: "自然日常台灣口音年輕女聲（casual / taiwan mandarin），聲線比 Katie 稍微柔一點，不夾嗓、不演戲。",
    url: "/audio/voice-lab/natural-tw/cand2_komin_backup.mp3",
  },
  {
    id: "r3-f-nydia-backup",
    code: "備選 #3",
    name: "Nydia — 清晰知性台灣女生朋友",
    voiceId: "92woP8p2Xhz1bZO9vExr",
    model: "eleven_flash_v2_5",
    stability: "0.58 / style 0.0",
    durationSec: "約 12 秒",
    styleTag: "口齒清晰・溫和自然・無大陸兒化音",
    note: "台灣年輕女聲（taiwan mandarin），吐字乾淨清楚、略帶知性溫暖，適合偏好清楚俐落講話節奏的聽感。",
    url: "/audio/voice-lab/natural-tw/cand3_nydia_backup.mp3",
  },
];

const R2_MALE_SAMPLES: VoiceSample[] = [
  {
    id: "r2-m-ameng-best",
    code: "R2 男主選（抽卡 #2）",
    name: "AMeng（純陪聊電話台詞・零幻覺＋嘆氣輕笑）",
    voiceId: "6nHtrY0bdH4FDasnUelr",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "18.4 秒",
    styleTag: "STT 100% 零英文幻覺・含真實嘆氣與輕笑・-19.2 LUFS",
    note: "純深夜電話陪聊新台詞，Scribe STT 逐字 100% 精準且捕捉到 [叹气声] 與 [笑声]，完整保留 AMeng 貼耳喉音。",
    url: "/audio/voice-lab/round2/r2_male_ameng_best_v3_s00.mp3",
  },
  {
    id: "r2-m-ameng-alt",
    code: "R2 男備選（抽卡 #4）",
    name: "AMeng（純陪聊電話台詞・零幻覺緊湊版）",
    voiceId: "6nHtrY0bdH4FDasnUelr",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "18.1 秒",
    styleTag: "STT 100% 零英文幻覺・-18.3 LUFS",
    note: "同台詞零幻覺版本，響度更飽滿且停頓乾淨，供比較語氣節奏。",
    url: "/audio/voice-lab/round2/r2_male_ameng_alt_v3_s00.mp3",
  },
  {
    id: "r2-m-akun",
    code: "R2 男對照",
    name: "Akun（純陪聊電話台詞・無瑕對照）",
    voiceId: "E8c1bekb52tdh7tvpKVK",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "15.5 秒",
    styleTag: "STT 100% 零幻覺・含嘆氣輕笑・-16.3 LUFS",
    note: "以完全相同的純陪聊電話台詞錄製，方便與 AMeng 貼耳喉音做最終二選一。",
    url: "/audio/voice-lab/round2/r2_male_akun_v3_s00.mp3",
  },
];

const R2_FEMALE_SAMPLES: VoiceSample[] = [
  {
    id: "r2-f-vd1",
    code: "R2 Voice Design #1",
    name: "錄音室零底噪・台灣深夜電話撒嬌女聲 #1",
    voiceId: "lkoPgQe7d4IX1fJLnFON",
    model: "Voice Design",
    stability: "Studio Preview",
    durationSec: "23.4 秒",
    styleTag: "零冷氣底噪（9 處 <-45dB 純淨停頓）・-18.6 LUFS",
    note: "依 23 歲台灣女生深夜電話貼耳氣音＋微醺撒嬌描述量身捏製，零背景底噪；選中後可一鍵存為永久 Voice ID。",
    url: "/audio/voice-lab/round2/r2_female_design_1.mp3",
  },
  {
    id: "r2-f-vd2",
    code: "R2 Voice Design #2",
    name: "錄音室零底噪・台灣深夜電話撒嬌女聲 #2",
    voiceId: "LGsxw07a0rV0y51q5rdP",
    model: "Voice Design",
    stability: "Studio Preview",
    durationSec: "21.7 秒",
    styleTag: "零冷氣底噪（10 處 <-45dB 純淨停頓）・-20.2 LUFS",
    note: "同組描述生成之第二款音色變體，氣音偏柔輕聲；選中後可一鍵存為永久 Voice ID。",
    url: "/audio/voice-lab/round2/r2_female_design_2.mp3",
  },
  {
    id: "r2-f-vd3",
    code: "R2 Voice Design #3",
    name: "錄音室零底噪・台灣深夜電話撒嬌女聲 #3",
    voiceId: "A7jQkPlhuBmICJdzXxve",
    model: "Voice Design",
    stability: "Studio Preview",
    durationSec: "23.4 秒",
    styleTag: "零冷氣底噪（10 處 <-45dB 純淨停頓）・-18.6 LUFS",
    note: "同組描述生成之第三款音色變體，音量飽滿且尾音軟糯；選中後可一鍵存為永久 Voice ID。",
    url: "/audio/voice-lab/round2/r2_female_design_3.mp3",
  },
  {
    id: "r2-f-katie",
    code: "R2 Shared 新候選",
    name: "Katie（自然溫柔台灣年輕女聲）",
    voiceId: "2Ez8rB0zMaOCQPxh6sZj",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "16.9 秒",
    styleTag: "無底噪・含真實嘆氣聲・-17.4 LUFS",
    note: "Shared Voices 新篩選，自然台灣年輕女聲，含真實 [叹气声] 與 5 處 <-45dB 乾淨停頓。",
    url: "/audio/voice-lab/round2/r2_female_shared_katie_v3_s00.mp3",
  },
];

const R2_CONTROL_SAMPLES: VoiceSample[] = [
  {
    id: "r2-c-ameng-v2",
    code: "R2 動態安全對照（男）",
    name: "AMeng（v2 + ffmpeg loudnorm -16 LUFS）",
    voiceId: "6nHtrY0bdH4FDasnUelr",
    model: "eleven_multilingual_v2",
    stability: "0.32 / style 0.45",
    durationSec: "18.0 秒",
    styleTag: "響度 -26.1 LUFS → -17.2 LUFS（+8.8 dB）・零英文幻覺",
    note: "驗證線上即時動態語音安全方案：v2 零英文幻覺，經 ffmpeg loudnorm 標準化後音量飽滿清晰。",
    url: "/audio/voice-lab/round2/r2_control_ameng_v2_loudnorm.mp3",
  },
  {
    id: "r2-c-jane-v2",
    code: "R2 動態安全對照（女）",
    name: "Jane（v2 + ffmpeg loudnorm -16 LUFS）",
    voiceId: "0Aj540a9UWvQPWdx9Zq4",
    model: "eleven_multilingual_v2",
    stability: "0.32 / style 0.45",
    durationSec: "15.9 秒",
    styleTag: "響度 -28.1 LUFS → -17.7 LUFS（+10.4 dB）・零英文幻覺",
    note: "Jane 走 v2 + loudnorm 響度拉齊對照，母帶底噪仍存在（0 處 <-45dB 靜音），供與上方 Voice Design 零底噪對比。",
    url: "/audio/voice-lab/round2/r2_control_jane_v2_loudnorm.mp3",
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
                  <dt className="text-mist/70">Voice ID / Preview ID</dt>
                  <dd className="font-mono text-cream">{s.voiceId}</dd>
                </div>
                <div>
                  <dt className="text-mist/70">模型 / 檔位 / 秒數</dt>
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
        <h1 className="mt-1 font-display text-3xl font-semibold text-cream">Round 2 純陪聊深夜電話聲線盲測室</h1>
        <p className="mt-2 text-sm text-mist">
          全面切換為 <strong className="text-amber">純深夜電話陪聊台詞</strong>（AMeng s=0.0 零幻覺抽卡精選、Voice Design 3 款錄音室零底噪台灣撒嬌女聲、Shared Katie、v2 + ffmpeg loudnorm -16 LUFS 對照組）。
        </p>
      </div>

      <SampleGrid
        title="🎙️ 自然台灣女生朋友 3 款精選（eleven_flash_v2_5・零夾子音）"
        subtitle="以完全相同的真實台灣朋友講電話台詞合成（stability 0.58, style 0.0），#1 Katie 已直接綁定上線，#2 Komin 與 #3 Nydia 供隨時試聽切換。"
        samples={R3_NATURAL_TW_FEMALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />

      <SampleGrid
        title="🥃 Round 2 男閨密組：AMeng 零幻覺抽卡精選 vs Akun（3 支）"
        subtitle="純深夜電話陪聊台詞，全數通過 ElevenLabs Scribe STT 逐字驗收，零英文幻覺。"
        samples={R2_MALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />

      <SampleGrid
        title="🍸 Round 2 女閨密組：Voice Design 零底噪撒嬌女聲 ＋ Katie（4 支）"
        subtitle="純深夜電話撒嬌台詞，3 款 Voice Design 均為錄音室零底噪（9–10 處 <-45dB 純淨停頓）。"
        samples={R2_FEMALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />

      <SampleGrid
        title="🎚️ Round 2 動態安全對照組：v2 ＋ ffmpeg loudnorm (-16 LUFS)（2 支）"
        subtitle="驗證即時動態語音採 eleven_multilingual_v2（stability 0.32, style 0.45）經 loudnorm 標準化後的響度與自然度。"
        samples={R2_CONTROL_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />
    </div>
  );
}
