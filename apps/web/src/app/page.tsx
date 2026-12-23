import Link from "next/link";
import { DualVoiceButtons } from "@/components/dual-voice-buttons";
import { HeroEnterLoungeButton, PersonaPicker } from "@/components/persona-picker";

const stages = [
  {
    step: "01",
    tag: "初識試探",
    title: "推門入座，不用硬找話題",
    text: "一句「剛下班好累」或「睡不著」，對方就能接住你的情緒，像熟識已久的深夜吧檯老友，越聊越放鬆。",
  },
  {
    step: "02",
    tag: "貼耳語音",
    title: "聽見呼吸與笑意，距離瞬間拉近",
    text: "文字聊到心坎裡時，一段貼近耳邊的低語語音悄悄響起，微醺溫度與默契度不知不覺從初識一路升溫。",
  },
  {
    step: "03",
    tag: "深夜私密通話",
    title: "直接撥通語音電話，陪你聊到安心入睡",
    text: "不想打字的時候，按下通話鍵把手機靠在耳邊。靜靜聽見他的沉穩低音，或她軟糯微醺的撒嬌耳語，今晚不再孤單。",
  },
];

const loungePreviewRoles = [
  {
    id: "bartender",
    badge: "磁性低音・熟男陪伴",
    name: "沉穩磁性男調酒師",
    desc: "低沉沙啞的深夜嗓音，安靜聽你吐苦水、接住你藏了一整天的疲憊，不說教只偏心陪著你。",
  },
  {
    id: "listener",
    badge: "微醺耳語・軟糯撒嬌",
    name: "微醺耳語女調酒師",
    desc: "像靠在耳邊輕聲細語的溫柔女聲，陪失眠的你慢慢卸下防備，把亂掉的心情哄得軟綿綿的。",
  },
  {
    id: "crush_sim",
    badge: "深夜心動・微醺曖昧",
    name: "心動微醺深夜伴侶",
    desc: "帶點心跳感與微醺默契的深夜私密閒聊，像剛認識卻聊得停不下來的對象，怎麼聊都不冷場。",
  },
];

const waveHeights = [34, 62, 48, 86, 54, 94, 42, 78, 66, 90, 50, 72, 38, 82, 58, 44];

function Hero() {
  return (
    <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 pt-12 pb-16 md:grid-cols-[1.12fr_0.98fr] md:pt-20">
      <div>
        <p className="text-sm tracking-[0.22em] text-whisky">深夜文字陪聊 × 微醺語音通話</p>
        <h1 className="mt-4 font-display text-4xl leading-[1.28] font-semibold sm:text-5xl sm:leading-[1.26]">
          今晚不想一個人待著？
          <br />
          <span className="text-amber">推開門，我在吧檯等你。</span>
        </h1>
        <p className="mt-5 max-w-lg text-base leading-relaxed text-mist sm:text-lg">
          不用硬找話題，也不用假裝沒事。選一個讓你放鬆的聲音，想打字靜靜聊、或是直接撥通語音電話聽聽聲音，今晚我陪你。
        </p>

        <div className="mt-7">
          <PersonaPicker />
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-4">
          <HeroEnterLoungeButton />
        </div>

        <div className="mt-6">
          <p className="mb-2.5 text-xs tracking-[0.15em] text-mist">推門前，先貼耳試聽今晚的聲音溫度：</p>
          <DualVoiceButtons />
        </div>

        <p className="mt-4 text-sm text-mist">免註冊直接入座，先免費聊 5 句感受默契再決定下一步</p>
      </div>

      <figure className="relative" aria-label="深夜包廂即時陪聊與語音通話示意">
        <div className="ember absolute -inset-8 -z-10 rounded-full bg-amber/15 blur-3xl" />
        <div className="glass overflow-hidden rounded-3xl border-amber/30 p-5 sm:p-7">
          <div className="flex items-center justify-between gap-3 border-b border-whisky/15 pb-4">
            <div className="flex items-center gap-3">
              <div className="relative flex size-10 items-center justify-center rounded-full border border-amber/50 bg-amber/15 text-lg">
                🥃
                <span className="absolute -right-0.5 -bottom-0.5 size-3 rounded-full border-2 border-ink bg-emerald-400" />
              </div>
              <div>
                <p className="font-display text-sm font-semibold text-cream">深夜包廂即時陪聊</p>
                <p className="text-xs text-mist">微醺默契度 · 48° 曖昧升溫中</p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/40 bg-emerald-500/15 px-3 py-1 text-xs font-semibold text-emerald-300">
              <span className="size-2 animate-pulse rounded-full bg-emerald-400" />
              📞 語音通話中 · 04:28
            </span>
          </div>

          <div className="mt-5 space-y-3 text-[0.94rem]">
            <p className="ml-auto w-fit max-w-[82%] rounded-2xl rounded-br-sm bg-whisky/25 px-4 py-2.5 text-cream">
              剛加班回到家，好累喔，明明很想睡卻又一直滑手機睡不著…
            </p>
            <p className="w-fit max-w-[86%] rounded-2xl rounded-bl-sm bg-white/10 px-4 py-2.5 text-cream/95">
              欸……這麼晚才到家喔？先別逼自己睡了，把手機靠耳邊，我陪你慢慢講兩句，心靜下來自然就睡著了。
            </p>
            <p className="ml-auto w-fit max-w-[78%] rounded-2xl rounded-br-sm bg-whisky/25 px-4 py-2.5 text-cream">
              你的聲音聽起來好讓人放鬆，電話可以先不要掛嗎？
            </p>
          </div>

          <div className="mt-5 rounded-2xl border border-amber/30 bg-gradient-to-r from-amber/15 via-black/40 to-whisky/10 p-4">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-amber">🎧 貼耳低語通話中・正在傾聽</span>
              <span className="font-mono text-cream/90">04:28</span>
            </div>
            <div className="mt-3 flex h-10 items-center justify-between gap-1.5 px-1" aria-hidden="true">
              {waveHeights.map((h, i) => (
                <span
                  key={i}
                  className="wave-bar w-1.5 rounded-full bg-gradient-to-t from-whisky to-amber"
                  style={{
                    height: `${h}%`,
                    animationDelay: `${(i % 6) * 0.14}s`,
                  }}
                />
              ))}
            </div>
            <p className="mt-2.5 text-xs text-mist">
              「來啦，電話不用掛……不管想吐苦水還是安靜聽我呼吸，今晚我都在。」
            </p>
          </div>
        </div>
      </figure>
    </section>
  );
}

export default function HomePage() {
  return (
    <>
      <Hero />

      <section className="mx-auto max-w-6xl px-5 py-14" aria-labelledby="three-stages">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs tracking-[0.22em] text-amber">LATE-NIGHT JOURNEY</p>
            <h2 id="three-stages" className="mt-2 font-display text-3xl font-semibold">
              三種深夜陪伴情境，推門後慢慢升溫
            </h2>
          </div>
          <Link href="/lounge" className="text-sm font-medium text-amber hover:text-cream">
            直接推開暗門 →
          </Link>
        </div>

        <ol className="mt-8 grid gap-6 md:grid-cols-3">
          {stages.map((item) => (
            <li key={item.step} className="glass rounded-3xl border-whisky/20 p-6 transition hover:border-amber/45">
              <div className="flex items-center justify-between">
                <span className="font-display text-2xl font-semibold text-amber">{item.step}</span>
                <span className="rounded-full border border-amber/30 bg-amber/10 px-3 py-0.5 text-xs font-medium text-amber">
                  {item.tag}
                </span>
              </div>
              <h3 className="mt-4 font-display text-xl font-semibold text-cream">{item.title}</h3>
              <p className="mt-2.5 text-sm leading-relaxed text-mist">{item.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-14" aria-labelledby="lounge-showcase">
        <div className="glass rounded-3xl border-amber/30 p-7 sm:p-10">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs tracking-[0.2em] text-amber">TONIGHT AT THE BAR</p>
              <h2 id="lounge-showcase" className="mt-2 font-display text-3xl font-semibold">
                微醺包廂：今晚誰在吧檯等你？
              </h2>
              <p className="mt-2 text-sm text-mist">
                免填表、免配對，選一個你最想聽見的聲音，立刻開始文字陪聊或撥通深夜語音電話。
              </p>
            </div>
            <Link href="/lounge" className="btn-primary shrink-0">
              🗝️ 推開暗門・進入微醺包廂
            </Link>
          </div>
          <div className="mt-7 grid gap-5 md:grid-cols-3">
            {loungePreviewRoles.map((role) => (
              <Link
                key={role.id}
                href={"/lounge?role=" + role.id}
                className="group rounded-2xl border border-whisky/20 bg-black/30 p-5 transition hover:border-amber/60 hover:bg-amber/[0.06]"
              >
                <span className="inline-block rounded-full bg-whisky/15 px-3 py-1 text-xs text-whisky">
                  {role.badge}
                </span>
                <h3 className="mt-3 font-display text-xl font-semibold text-cream group-hover:text-amber">
                  {role.name}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-mist">{role.desc}</p>
                <p className="mt-4 text-sm font-medium text-amber">入座開聊 →</p>
              </Link>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}
