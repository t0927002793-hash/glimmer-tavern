import type { Metadata } from "next";
import { VoiceLabClient } from "@/components/voice-lab-client";

export const metadata: Metadata = {
  title: "內部聲線海選實驗室",
  robots: { index: false, follow: false },
};

export default function VoiceLabPage() {
  return <VoiceLabClient />;
}
