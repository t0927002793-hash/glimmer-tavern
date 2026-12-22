import Link from "next/link";
import { getPassDailyLimit } from "@/lib/site";

const steps = [
  { title: "上傳聊天截圖", text: "支援 LINE、IG、微信，一次 1 到 3 張。可補充你們的關係與最想知道的事。" },
  { title: "先看免費初探", text: "關係溫度、三個情緒標籤與一段初步診斷，看完再決定要不要繼續。" },
  { title: "解鎖完整報告", text: "付款確認後立即線上交付，回訊建議可直接複製，語音錦囊可線上聽也可下載。" },
];

const faqs = [
  {
    q: "付款後多久可以看到完整內容？",
    a: "線上刷卡付款成功後即時解鎖。轉帳付款請上傳轉帳成功截圖，系統確認後立即解鎖；若截圖資訊不足，會改由專人確認。",
  },
  {
    q: "我的聊天截圖會被保存嗎？",
    a: "截圖僅供當次分析，我們不會將原圖存入資料庫，並於 24 小時內自動清除。詳細處理方式請見隱私權政策。",
  },
  {
    q: "分析結果一定準確嗎？",
    a: "報告由 AI 根據截圖內容產生，提供的是溝通角度與回覆建議，不代表對方真實想法，也不保證任何關係結果。",
  },
  {
    q: "可以退款嗎？",
    a: "單次分析報告（NT$199）付款確認並提供內容後，不適用 7 日無條件退貨。7 日通行證（NT$599）的通行碼未啟用前 7 日內可申請全額退費；啟用後依未到期天數比例計算退費。詳細條件請見數位商品退款政策。",
  },
];

function Hero() {
  return (
    <section className="mx-auto grid max-w-6xl items-center gap-14 px-5 pt-14 pb-20 md:grid-cols-[1.1fr_1fr] md:pt-24">
      <div>
        <p className="text-sm tracking-[0.2em] text-whisky">AI 情感對話策略分析</p>
        <h1 className="mt-4 font-display text-4xl leading-[1.3] font-semibold sm:text-5xl sm:leading-[1.3]">
          那句「再看看吧」，
          <br />
          <span className="text-amber">到底是什麼意思？</span>
        </h1>
        <p className="mt-6 max-w-md text-lg text-mist">
          把聊天截圖放上吧檯。我們幫你看懂語氣、停頓與沒說出口的顧慮，再陪你想好下一句怎麼回。
        </p>
        <div className="mt-9 flex flex-wrap items-center gap-4">
          <Link href="/app" className="btn-primary text-lg">
            免費看初步診斷
          </Link>
          <Link href="#plans" className="btn-ghost">
            方案與價格
          </Link>
        </div>
        <p className="mt-4 text-sm text-mist">免註冊，看完初步診斷再決定是否付費</p>
      </div>

      <figure className="relative" aria-label="分析報告示意">
        <div className="ember absolute -inset-8 -z-10 rounded-full bg-amber/15 blur-3xl" />
        <div className="glass rounded-3xl p-5 sm:p-7">
          <div className="space-y-3 text-[0.95rem]">
            <p className="ml-auto w-fit max-w-[80%] rounded-2xl rounded-br-sm bg-whisky/25 px-4 py-2">
              這週末要不要一起吃飯？
            </p>
            <p className="w-fit max-w-[80%] rounded-2xl rounded-bl-sm bg-white/10 px-4 py-2">最近比較忙，再看看吧</p>
            <p className="w-fit max-w-[80%] rounded-2xl rounded-bl-sm bg-white/10 px-4 py-2">你呢，這週還好嗎</p>
          </div>
          <div className="mt-6 border-t border-whisky/15 pt-5">
            <div className="flex items-baseline justify-between">
              <span className="text-sm text-mist">關係溫度</span>
              <span className="font-display text-3xl text-amber">62°</span>
            </div>
            <div className="mt-2 h-1.5 rounded-full bg-white/10">
              <div className="h-full w-[62%] rounded-full bg-gradient-to-r from-whisky to-amber" />
            </div>
            <p className="mt-4 text-sm leading-relaxed text-cream/90">
              他沒有答應，卻主動把話題交還給你。門還開著，只是現在的他拿不出一個確定的時間。
            </p>
          </div>
        </div>
        <figcaption className="mt-3 text-center text-xs text-mist">示意內容，非真實用戶對話</figcaption>
      </figure>
    </section>
  );
}

function Plan(props: {
  name: string;
  price: number;
  unit: string;
  summary: string;
  items: string[];
  delivery: string;
  href: string;
  cta: string;
  featured?: boolean;
}) {
  return (
    <article className={`glass flex flex-col rounded-3xl p-7 sm:p-9 ${props.featured ? "border-amber/45" : ""}`}>
      <h3 className="font-display text-2xl font-semibold">{props.name}</h3>
      <p className="mt-3 text-mist">{props.summary}</p>
      <p className="mt-6 flex items-baseline gap-2">
        <span className="font-display text-5xl font-semibold text-amber">NT${props.price}</span>
        <span className="text-mist">／{props.unit}</span>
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
      <Link href={props.href} className={`${props.featured ? "btn-primary" : "btn-ghost"} mt-auto`}>
        {props.cta}
      </Link>
    </article>
  );
}

export default function HomePage() {
  const limit = getPassDailyLimit();
  return (
    <>
      <Hero />

      <section className="mx-auto max-w-6xl px-5 py-14" aria-labelledby="how">
        <h2 id="how" className="font-display text-3xl font-semibold">
          三步，看懂一段對話
        </h2>
        <ol className="mt-10 grid gap-8 md:grid-cols-3">
          {steps.map((step, index) => (
            <li key={step.title} className="border-t border-whisky/25 pt-5">
              <span className="font-display text-amber">{index + 1}</span>
              <h3 className="mt-1 text-lg font-semibold">{step.title}</h3>
              <p className="mt-2 text-mist">{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="plans" className="mx-auto max-w-6xl scroll-mt-20 px-5 py-14" aria-labelledby="plans-title">
        <h2 id="plans-title" className="font-display text-3xl font-semibold">
          方案與價格
        </h2>
        <div className="mt-10 grid gap-6 md:grid-cols-2">
          <Plan
            name="AI 情感對話策略分析報告"
            price={199}
            unit="單次"
            summary="為眼前這一段對話，找到下一句話。"
            items={[
              "對方潛台詞底牌與關鍵句拆解",
              "情緒紅綠燈與風險判斷",
              "3 組可複製貼上的高情商回訊",
              "45 秒專屬語音錦囊，可下載",
            ]}
            delivery="付款確認後立即於網頁解鎖，全程線上交付，無實體寄送。"
            href="/app?plan=SINGLE_199"
            cta="立即體驗單次分析"
          />
          <Plan
            featured
            name="微光靈犀伴侶 7 日數位陪伴通行證"
            price={599}
            unit="7 日"
            summary="關係正在變化的這一週，每一步都有人陪你想。"
            items={[
              `7 日內暢用深度對話分析，每日上限 ${limit} 次`,
              "每次分析皆含完整報告與語音錦囊",
              "延續先前對話脈絡，不必每次重頭說起",
              "包含本次上傳對話的完整報告",
            ]}
            delivery="付款確認後立即核發專屬通行碼，自核發起 7 日（168 小時）內有效。"
            href="/app?plan=PASS_599"
            cta="立即體驗 7 日通行證"
          />
        </div>
        <p className="mt-6 text-sm text-mist">
          單次分析報告一經提供即完成交付；7 日通行證的通行碼未啟用前 7 日內可申請全額退費，啟用後依未到期天數比例計算退費。購買前請先閱讀
          <Link href="/refund" className="text-whisky underline underline-offset-4">
            數位商品退款政策
          </Link>
          。
        </p>
      </section>

      <section className="mx-auto max-w-3xl px-5 py-14" aria-labelledby="faq">
        <h2 id="faq" className="font-display text-3xl font-semibold">
          常見問題
        </h2>
        <div className="mt-8 divide-y divide-whisky/15 border-y border-whisky/15">
          {faqs.map((item) => (
            <details key={item.q} className="group py-5">
              <summary className="flex list-none items-center justify-between gap-4 font-semibold">
                {item.q}
                <span className="text-xl text-whisky transition-transform group-open:rotate-45" aria-hidden="true">
                  +
                </span>
              </summary>
              <p className="mt-3 text-mist">{item.a}</p>
            </details>
          ))}
        </div>
      </section>
    </>
  );
}
