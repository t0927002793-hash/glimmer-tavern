"use client";

import { useEffect, useRef, useState } from "react";

type Props = {
  className?: string;
  compact?: boolean;
};

export function DemoVoiceButton({ className = "", compact = false }: Props) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const audio = new Audio("/audio/demo-voice-tip.mp3?v=9");
    audio.preload = "none";
    const onEnded = () => setPlaying(false);
    const onPause = () => setPlaying(false);
    audio.addEventListener("ended", onEnded);
    audio.addEventListener("pause", onPause);
    audioRef.current = audio;
    return () => {
      audio.pause();
      audio.removeEventListener("ended", onEnded);
      audio.removeEventListener("pause", onPause);
    };
  }, []);

  function toggle() {
    const audio = audioRef.current;
    if (!audio) return;
    if (playing) {
      audio.pause();
      setPlaying(false);
    } else {
      audio.currentTime = 0;
      void audio.play().then(
        () => setPlaying(true),
        () => setPlaying(false),
      );
    }
  }

  return (
    <button
      type="button"
      onClick={toggle}
      className={
        "inline-flex items-center justify-center gap-2 rounded-full border border-amber/50 bg-amber/15 font-medium text-amber transition hover:bg-amber/25 " +
        (compact ? "px-4 py-2 text-sm " : "px-5 py-2.5 text-sm sm:text-base ") +
        className
      }
      aria-pressed={playing}
    >
      <span aria-hidden="true">{playing ? "⏸" : "▶"}</span>
      <span>{playing ? "暫停試聽（10 秒語音範例）" : "試聽 10 秒語音錦囊範例"}</span>
    </button>
  );
}
