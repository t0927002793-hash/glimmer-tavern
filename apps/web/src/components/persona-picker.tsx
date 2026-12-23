"use client";

import { usePersona, type Persona } from "@/lib/persona";

const OPTIONS: { value: Persona; label: string }[] = [
  { value: "male", label: "🥃 找男閨密拆解（磁性低音・看穿男人底牌）" },
  { value: "female", label: "🍸 找女閨密支招（微醺耳語・曖昧拉扯軍師）" },
];

export function PersonaPicker({ compact = false, title = "今晚想找誰陪你拆解？" }: { compact?: boolean; title?: string }) {
  const [persona, setPersona] = usePersona();
  return (
    <div className={compact ? "" : "space-y-2"}>
      {title && <p className="mb-2 text-sm font-semibold text-cream/90">{title}</p>}
      <div
        role="radiogroup"
        aria-label="選擇男閨密或女閨密"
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
