"use client";

import { useEffect, useRef, useState } from "react";

type Voice = "male" | "female";

const SOURCES: Record<Voice, string> = {
  male: "/audio/demo-voice-male.mp3?v=8",
  female: "/audio/demo-voice-female.mp3?v=8",
};

const LABELS: Record<Voice, string> = {
  male: "🎧 試聽磁性男調酒師 (18秒)",
  female: "🎧 試聽微醺女調酒師 (17秒)",
};

// 全站同一時間只允許一段試聽播放，切換聲道時自動停掉上一段
let currentAudio: HTMLAudioElement | null = null;
const STOP_EVENT = "glimmer-demo-voice-stop";

export function DualVoiceButtons({ className = "", compact = false }: { className?: string; compact?: boolean }) {
  const audios = useRef<Partial<Record<Voice, HTMLAudioElement>>>({});
  const [playing, setPlaying] = useState<Voice | null>(null);

  useEffect(() => {
    const onStop = () => setPlaying(null);
    window.addEventListener(STOP_EVENT, onStop);
    const created = audios.current;
    return () => {
      window.removeEventListener(STOP_EVENT, onStop);
      Object.values(created).forEach((audio) => audio?.pause());
    };
  }, []);

  function getAudio(voice: Voice) {
    let audio = audios.current[voice];
    if (!audio) {
      audio = new Audio(SOURCES[voice]);
      audio.preload = "none";
      audio.addEventListener("ended", () => setPlaying((value) => (value === voice ? null : value)));
      audios.current[voice] = audio;
    }
    return audio;
  }

  function toggle(voice: Voice) {
    const audio = getAudio(voice);
    if (playing === voice) {
      audio.pause();
      setPlaying(null);
      return;
    }
    if (currentAudio && currentAudio !== audio) currentAudio.pause();
    window.dispatchEvent(new Event(STOP_EVENT));
    currentAudio = audio;
    audio.currentTime = 0;
    void audio.play().then(
      () => setPlaying(voice),
      () => setPlaying(null),
    );
  }

  return (
    <div className={"flex flex-wrap items-center gap-2.5 " + className}>
      {(["male", "female"] as Voice[]).map((voice) => {
        const active = playing === voice;
        return (
          <button
            key={voice}
            type="button"
            onClick={() => toggle(voice)}
            aria-pressed={active}
            className={
              "inline-flex items-center justify-center gap-2 rounded-full border font-semibold transition " +
              (compact ? "px-4 py-2 text-sm " : "px-5 py-2.5 text-sm sm:text-base ") +
              (active
                ? "border-amber bg-amber text-ink shadow-[0_0_20px_rgba(232,184,109,0.45)]"
                : "border-amber/60 bg-gradient-to-r from-amber/25 to-whisky/20 text-amber shadow-[0_0_14px_rgba(232,184,109,0.18)] hover:from-amber/40 hover:to-whisky/30")
            }
          >
            <span>{active ? "⏸ 暫停試聽" : LABELS[voice]}</span>
          </button>
        );
      })}
    </div>
  );
}
