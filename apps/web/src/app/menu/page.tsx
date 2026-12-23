import type { Metadata } from "next";
import Link from "next/link";
import { DualVoiceButtons } from "@/components/dual-voice-buttons";

export const metadata: Metadata = {
  title: "微光酒單｜方案與價格",
  description: "微光酒館深夜陪伴方案：NT$599 七日專屬包廂通行證與 NT$199 單晚微光特調專屬語音體驗。",
};

type PlanProps = {
  name: string;
  officialItemName?: string;
  price: number;
  unit: string;
  summary: string;
  items: string[];
  delivery: string;
  href: string;
  cta: string;
  featured?: boolean;
};

function MenuPlanCard(props: PlanProps) {
  return (
    <article
      className={
        "glass flex flex-col rounded-3xl p-7 sm:p-8 " +
        (props.featured ? "border-amber/55 bg-amber/[0.07]" : "border-whisky/25")
      }
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-display text-2xl font-semibold text-cream">{props.name}</h2>
        {props.featured && (
          <span className="shrink-0 rounded-full bg-amber/20 px-3 py-1 text-xs font-semibold text-amber">
            最受歡迎
          </span>
        )}
      </div>
      {props.officialItemName && (
        <p className="mt-1 text-xs text-mist/80">官方商品名稱：{props.officialItemName}</p>
      )}
      <p className="mt-2 text-mist">{props.summary}</p>
      <p className="mt-6 flex items-baseline gap-2">
        <span className="font-display text-4xl font-semibold text-amber">NT${props.price}</span>
        <span className="text-sm text-mist">／{props.unit}</span>
      </p>
      <p className="mt-1 text-sm text-mist">新台幣含稅價，無其他費用，不會自動續扣</p>
      <ul className="mt-7 space-y-3">
        {props.items.map((item) => (
          <li key={item} className="flex gap-3">
            <svg viewBox="0 0 20 20" className="mt-1.5 size-4 shrink-0 text-amber" aria-hidden="true">
              <path d="m4 10.5 4 4 8-9" fill="none" stroke="currentColor" strokeWidth="2" />
            </svg>
            <span>{item}</span>
          </li>
        ))}
      </ul>
      <p className="mt-7 mb-8 rounded-2xl bg-black/25 p-4 text-sm text-mist">
        <strong className="text-cream">交付方式：</strong>
        {props.delivery}
      </p>
      <Link href={props.href} className={(props.featured ? "btn-primary" : "btn-ghost") + " mt-auto w-full text-center"}>
        {props.cta}
      </Link>
    </article>
  );
}

export default function MenuPage() {
  return (
    <div className="mx-auto max-w-6xl px-5 py-14">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs tracking-[0.22em] text-amber">GLIMMER TAVERN MENU</p>
          <h1 className="mt-2 font-display text-3xl font-semibold sm:text-4xl">微光酒單</h1>
          <p className="mt-2 max-w-xl text-sm text-mist">
            先聽聽男／女調酒師的貼耳嗓音，再挑一杯今晚最想留在耳邊的陪伴方案。
          </p>
        </div>
        <DualVoiceButtons compact />
      </div>

      <div className="mt-10 grid gap-6 md:grid-cols-2">
        <MenuPlanCard
          featured
          name="微光靈犀伴侶 7 日數位陪伴通行證"
          price={599}
          unit="7 日"
          summary="接下來七個夜晚，把專屬包廂鑰匙留在你手裡。"
          items={[
            "7 日內無限文字暢聊陪伴",
            "每日深夜語音電話與貼耳語音訊息互動",
            "延續專屬記憶脈絡，記得你說過的每件心事",
            "駐店男／女角色隨心切換陪伴",
          ]}
          delivery="藍新金流（NewebPay）付款確認後立即核發專屬通行碼，自核發起 7 日（168 小時）內有效。"
          href="/app?plan=PASS_599"
          cta="🗝️ 收下 7 日專屬包廂鑰匙（NT$599）"
        />

        <MenuPlanCard
          name="微光特調・單晚專屬語音陪伴"
          officialItemName="微光情感對話策略分析報告（單次）"
          price={199}
          unit="單次"
          summary="為今晚這段睡不著的時刻，點一杯專屬貼耳聲音陪伴。"
          items={[
            "單晚微醺心事深度傾訴",
            "45 秒專屬貼耳語音溫柔回應（可收藏下載）",
            "適合今晚只想先聽見一段專屬聲音陪伴的你",
          ]}
          delivery="藍新金流（NewebPay）付款確認後立即於網頁解鎖，全程線上交付，無實體寄送。"
          href="/app?plan=SINGLE_199"
          cta="🥃 點一杯微光特調（NT$199）"
        />
      </div>

      <div className="glass mt-8 flex flex-wrap items-center justify-between gap-4 rounded-3xl border-whisky/25 p-6">
        <div>
          <p className="text-xs tracking-[0.18em] text-amber">REGULAR GUEST TOP-UP</p>
          <h2 className="mt-1 font-display text-xl font-semibold text-cream">🥃 深夜通話加時微醺杯（NT$199）</h2>
          <p className="mt-1 text-sm text-mist">
            聊到捨不得掛電話？隨時加點一杯，為今晚延續專屬語音通話與貼耳聲音陪伴。
          </p>
        </div>
        <Link href="/app?plan=SINGLE_199" className="btn-ghost shrink-0">
          立即加點（NT$199）
        </Link>
      </div>

      <p className="mt-6 text-sm text-mist">
        單次方案一經提供即完成交付；7 日通行證的通行碼未啟用前 7 日內可申請全額退費，啟用後依未到期天數比例計算退費。購買前可先查閱
        <Link href="/refund" className="text-whisky underline underline-offset-4">
          數位商品退款政策
        </Link>
        。
      </p>
    </div>
  );
}
