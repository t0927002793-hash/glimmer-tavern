import type { Metadata } from "next";
import { TavernApp } from "@/components/tavern/tavern-app";
import { getLiffId } from "@/lib/site";

export const metadata: Metadata = { title: "對話分析", robots: { index: false } };

type Params = Promise<Record<string, string | string[] | undefined>>;

export default async function AppPage({ searchParams }: { searchParams: Params }) {
  const { order, plan, payment } = await searchParams;
  return (
    <div className="mx-auto max-w-3xl px-5 pt-10">
      <TavernApp
        liffId={getLiffId()}
        initialOrder={typeof order === "string" ? order : ""}
        initialPlan={plan === "PASS_599" ? "PASS_599" : "SINGLE_199"}
        payment={typeof payment === "string" ? payment : ""}
      />
    </div>
  );
}
