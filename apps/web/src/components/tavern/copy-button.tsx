"use client";

import { useState } from "react";

export function CopyButton({ text, label = "複製" }: { text: string; label?: string }) {
  const [state, setState] = useState<"idle" | "done" | "failed">("idle");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("done");
    } catch {
      setState("failed");
    }
    setTimeout(() => setState("idle"), 2000);
  }

  return (
    <button type="button" onClick={() => void copy()} className="btn-ghost shrink-0 text-sm" aria-live="polite">
      {{ idle: label, done: "已複製", failed: "請長按文字複製" }[state]}
    </button>
  );
}
