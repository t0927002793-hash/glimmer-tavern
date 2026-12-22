import type { Metadata } from "next";
import { Suspense } from "react";
import { LoungeClient } from "@/components/lounge/lounge-client";

export const metadata: Metadata = {
  title: "微醺包廂｜一對一情境陪聊與對話演練",
  description: "AI 虛擬角色溝通演練與數位情境陪伴服務（非真人隨機交友配對），提供三大駐店角色每日免費試聊 5 句。",
};

export default function LoungePage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-5xl px-5 py-16 text-mist">正在開啟微醺包廂…</div>}>
      <LoungeClient />
    </Suspense>
  );
}
