"use client";

import { useEffect, useRef, useState } from "react";

type Voice = "male" | "female";

const SOURCES: Record<Voice, string> = {
  male: "/audio/demo-voice-male.mp3?v=8",
  female: "/audio/demo-voice-female.mp3?v=9",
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