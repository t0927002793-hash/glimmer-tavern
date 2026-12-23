import type { Metadata } from "next";
import { Suspense } from "react";
import { LoungeClient } from "@/components/lounge/lounge-client";

export const metadata: Metadata = {
  title: "微醺包廂｜深夜文字陪聊與語音通話",
  description: "推開微光酒館微醺包廂暗門，選一個讓你放鬆的聲音，深夜文字陪聊或直接撥通貼耳語音電話。",
};

export default function LoungePage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-5xl px-5 py-16 text-mist">正在推開微醺包廂暗門…</div>}>
      <LoungeClient />
    </Suspense>
  );
}
