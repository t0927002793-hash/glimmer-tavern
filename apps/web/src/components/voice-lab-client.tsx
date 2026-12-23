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

const R2_MALE_SAMPLES: VoiceSample[] = [
  {
    id: "r2-m-ameng-best",
    code: "R2 男主選（抽卡 #1）",
    name: "AMeng（s=0.0 零幻覺＋真實輕笑）",
    voiceId: "6nHtrY0bdH4FDasnUelr",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "23.9 秒",
    styleTag: "STT 100% 零英文幻覺・含真實輕笑・-18.5 dB",
    note: "新台詞避開「首先停」諧音，Scribe STT 逐字 100% 正確且捕捉到 [輕笑聲]，完整保留 AMeng 貼耳喉音與深夜侵略感。",
    url: "/audio/voice-lab/round2/r2_male_ameng_best_v3_s00.mp3",
  },
  {
    id: "r2-m-ameng-alt",
    code: "R2 男備選（抽卡 #4）",
    name: "AMeng（s=0.0 零幻覺・緊湊節奏）",
    voiceId: "6nHtrY0bdH4FDasnUelr",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "21.1 秒",
    styleTag: "STT 100% 零英文幻覺・俐落 21 秒・-18.6 dB",
    note: "同台詞零幻覺版本，語速較抽卡 #1 更緊湊俐落，供比較停頓節奏。",
    url: "/audio/voice-lab/round2/r2_male_ameng_alt_v3_s00.mp3",
  },
  {
    id: "r2-m-akun",
    code: "R2 男對照",
    name: "Akun（s=0.0 新台詞無瑕對照）",
    voiceId: "E8c1bekb52tdh7tvpKVK",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "21.1 秒",
    styleTag: "STT 100% 零幻覺・低沉穩重・-17.1 dB",
    note: "以完全相同的新台詞錄製，方便與 AMeng 貼耳喉音做最終二選一。",
    url: "/audio/voice-lab/round2/r2_male_akun_v3_s00.mp3",
  },
];

const R2_FEMALE_SAMPLES: VoiceSample[] = [
  {
    id: "r2-f-vd1",
    code: "R2 Voice Design #1",
    name: "錄音室零底噪・台灣微醺撒嬌女聲 #1",
    voiceId: "J36FFoURfUqoP6COvw8W",
    model: "Voice Design",
    stability: "Studio Preview",
    durationSec: "23.9 秒",
    styleTag: "零冷氣底噪（11 處 <-45dB 純淨停頓）・-18.8 dB",
    note: "依 23 歲台灣女生深夜貼耳氣音＋微醺撒嬌描述量身捏製，零背景底噪；選中後可一鍵存為永久 Voice ID。",
    url: "/audio/voice-lab/round2/r2_female_design_1.mp3",
  },
  {
    id: "r2-f-vd2",
    code: "R2 Voice Design #2",
    name: "錄音室零底噪・台灣微醺撒嬌女聲 #2",
    voiceId: "giznLAytuEcM7PlfkJt4",
    model: "Voice Design",
    stability: "Studio Preview",
    durationSec: "23.4 秒",
    styleTag: "零冷氣底噪（10 處 <-45dB 純淨停頓）・-22.5 dB",
    note: "同組描述生成之第二款音色變體，氣音偏柔輕聲；選中後可一鍵存為永久 Voice ID。",
    url: "/audio/voice-lab/round2/r2_female_design_2.mp3",
  },
  {
    id: "r2-f-vd3",
    code: "R2 Voice Design #3",
    name: "錄音室零底噪・台灣微醺撒嬌女聲 #3",
    voiceId: "VuAYE7fhdj6bphsmoxD0",
    model: "Voice Design",
    stability: "Studio Preview",
    durationSec: "24.3 秒",
    styleTag: "零冷氣底噪（8 處 <-45dB 純淨停頓）・-18.0 dB",
    note: "同組描述生成之第三款音色變體，音量最飽滿且「心裡著急」咬字最清晰；選中後可一鍵存為永久 Voice ID。",
    url: "/audio/voice-lab/round2/r2_female_design_3.mp3",
  },
  {
    id: "r2-f-katie",
    code: "R2 Shared 新候選",
    name: "Katie（自然溫柔台灣年輕女聲）",
    voiceId: "2Ez8rB0zMaOCQPxh6sZj",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "20.7 秒",
    styleTag: "無底噪・STT 100% 乾淨＋真實嘆氣聲・-18.5 dB",
    note: "Shared Voices 新篩選（排除 Nydia/Komin/Shusita/Jane），自然 conversational 台灣年輕女聲，含真實 [嘆气声] 且 5 處 <-45dB 乾淨停頓。",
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
    durationSec: "21.6 秒",
    styleTag: "響度 -27.0 dB → -17.0 dB（+10 dB）・零英文幻覺",
    note: "驗證線上 45 秒付費動態語音安全方案：v2 低穩定度保留氣音＋零英文幻覺，經 ffmpeg loudnorm 徹底解決 v2 音量過小問題。",
    url: "/audio/voice-lab/round2/r2_control_ameng_v2_loudnorm.mp3",
  },
  {
    id: "r2-c-jane-v2",
    code: "R2 動態安全對照（女）",
    name: "Jane（v2 + ffmpeg loudnorm -16 LUFS）",
    voiceId: "0Aj540a9UWvQPWdx9Zq4",
    model: "eleven_multilingual_v2",
    stability: "0.32 / style 0.45",
    durationSec: "19.3 秒",
    styleTag: "響度 -25.6 dB → -18.4 dB（+7.2 dB）・零英文幻覺",
    note: "Jane 走 v2 + loudnorm 響度已拉齊，但因母帶本身含冷氣底噪（0 處 <-45dB 靜音），供與上方 Voice Design / Katie 乾淨底噪做對比。",
    url: "/audio/voice-lab/round2/r2_control_jane_v2_loudnorm.mp3",
  },
];

const FEMALE_SAMPLES: VoiceSample[] = [
  {
    id: "f-a1",
    code: "R1 候選 A1",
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
    code: "R1 候選 A2（現行線上）",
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
    code: "R1 候選 B",
    name: "Jane（低沉微醺御姐）",
    voiceId: "0Aj540a9UWvQPWdx9Zq4",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "20.7 秒",
    styleTag: "低沉慵懶・慢節奏御姐",
    note: "低音沉穩、貼耳慵懶，帶成熟酒館女主人氛圍（原始母帶帶環境底噪）。",
    url: "/audio/voice-lab/female_B_jane_v3_s00_creative.mp3",
  },
  {
    id: "f-c1",
    code: "R1 候選 C1",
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
    code: "R1 候選 C2",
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
    code: "R1 候選 A1",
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
    code: "R1 候選 A2（現行線上）",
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
    code: "R1 候選 B",
    name: "AMeng（台灣熟男對照組）",
    voiceId: "6nHtrY0bdH4FDasnUelr",
    model: "eleven_v3",
    stability: "0.0 (Creative)",
    durationSec: "21.7 秒",
    styleTag: "台灣男聲・自然聊天感",
    note: "Round 1 原版（第 6 秒有英文幻覺），供與上方 Round 2 零幻覺抽卡精選對照。",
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
        <h1 className="mt-1 font-display text-3xl font-semibold text-cream">台灣真人聲線 × 呼吸感海選盲測室</h1>
        <p className="mt-2 text-sm text-mist">
          最上方為 <strong className="text-amber">Round 2 深水區重製海選</strong>（AMeng s=0.0 零幻覺抽卡精選、Voice Design 3 款錄音室零底噪台灣撒嬌女聲、Shared 新候選 Katie、v2 + ffmpeg loudnorm -16 LUFS 動態安全對照）；下方保留 Round 1 基準檔供 A/B 盲測比較。
        </p>
      </div>

      <SampleGrid
        title="🥃 Round 2 男閨密組：AMeng 零幻覺抽卡精選 vs Akun（3 支）"
        subtitle="新台詞避開「首先停」諧音，全數通過 ElevenLabs Scribe STT 逐字驗收，零英文幻覺。"
        samples={R2_MALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />

      <SampleGrid
        title="🍸 Round 2 女閨密組：Voice Design 零底噪撒嬌女聲 ＋ Katie（4 支）"
        subtitle="新台詞避開「刪掉／心癢癢」與「妳→奶」誤讀；3 款 Voice Design 均為錄音室零底噪，另附 Shared 新候選 Katie (v3 s=0.0)。"
        samples={R2_FEMALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />

      <SampleGrid
        title="🎚️ Round 2 動態安全對照組：v2 ＋ ffmpeg loudnorm (-16 LUFS)（2 支）"
        subtitle="驗證線上 45 秒付費動態語音採 eleven_multilingual_v2（stability 0.32, style 0.45）經 loudnorm 響度標準化後的實聽效果。"
        samples={R2_CONTROL_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />

      <hr className="my-12 border-whisky/25" />

      <div className="rounded-2xl border border-whisky/20 bg-black/20 px-5 py-3">
        <p className="text-xs uppercase tracking-widest text-mist/80">Round 1 Baseline Archive</p>
        <p className="mt-0.5 text-sm text-mist">以下為 Round 1 基準海選留檔，供對照底噪與咬字改善幅度。</p>
      </div>

      <SampleGrid
        title="🍸 Round 1 女閨密組（5 支留檔）"
        subtitle="Round 1 原始台詞基準對照。"
        samples={FEMALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />

      <SampleGrid
        title="🥃 Round 1 男閨密組（3 支留檔）"
        subtitle="Round 1 原始台詞基準對照。"
        samples={MALE_SAMPLES}
        activeId={activeId}
        onToggle={togglePlay}
      />
    </div>
  );
}
