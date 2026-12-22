import type { ReactNode } from "react";

export function LegalPage({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  return (
    <article className="mx-auto max-w-3xl px-5 pt-14">
      <h1 className="font-display text-4xl font-semibold">{title}</h1>
      <p className="mt-3 text-sm text-mist">生效日期：2026 年 12 月 23 日</p>
      <p className="mt-6 text-lg text-cream/90">{intro}</p>
      <div className="mt-10 space-y-10 text-cream/85 [&_a]:text-whisky [&_a]:underline [&_a]:underline-offset-4 [&_li]:mt-2 [&_ol]:list-decimal [&_ol]:pl-6 [&_p+p]:mt-3 [&_ul]:list-disc [&_ul]:pl-6">
        {children}
      </div>
    </article>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="mb-3 text-xl font-semibold text-cream">{title}</h2>
      {children}
    </section>
  );
}
