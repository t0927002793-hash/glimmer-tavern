"use client";

import Link from "next/link";
import { usePersona, type Persona } from "@/lib/persona";

const OPTIONS: { value: Persona; label: string }[] = [
  { value: "male", label: "🥃 今晚找他陪聊（磁性低音・沉穩熟男嗓音）" },
  { value: "female", label: "🍸 今晚找她陪聊（微醺耳語・溫柔撒嬌嗓音）" },
];

export function PersonaPicker({
  compact = false,
  title = "今晚想聽誰的聲音陪你？",
}: {
  compact?: boolean;
  title?: string;
}) {
  const [persona, setPersona] = usePersona();
  return (
    <div className={compact ? "" : "space-y-2"}>
      {title && <p className="mb-2 text-sm font-semibold text-cream/90">{title}</p>}
      <div
        role="radiogroup"
        aria-label="選擇今晚陪聊的調酒師聲線"
        className="inline-flex w-full flex-col gap-1.5 rounded-2xl border border-amber/35 bg-black/35 p-1.5 sm:w-auto sm:flex-row sm:rounded-full"
      >
        {OPTIONS.map((option) => {
          const active = persona === option.value;
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => setPersona(option.value)}
              className={
                "rounded-full px-4 py-2 text-left text-sm font-semibold transition sm:text-center " +
                (active
                  ? "bg-gradient-to-r from-amber to-whisky text-ink shadow-[0_0_18px_rgba(232,184,109,0.35)]"
                  : "text-cream/80 hover:bg-amber/10 hover:text-amber")
              }
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function HeroEnterLoungeButton() {
  const [persona] = usePersona();
  const role = persona === "female" ? "listener" : "bartender";
  return (
    <Link href={"/lounge?role=" + role} className="btn-primary px-7 py-3.5 text-base shadow-[0_12px_36px_-10px_rgba(224,159,62,0.55)] sm:text-lg">
      🗝️ 推開暗門・進入微醺包廂
    </Link>
  );
}
