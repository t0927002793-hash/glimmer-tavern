"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError, errorText } from "@/lib/api";

type RoleId = "bartender" | "listener" | "crush_sim";

type MemorySnapshot = {
  role: string;
  has_memories: boolean;
  preferred_nickname: string;
  habits: string[];
  life_events: string[];
  emotional_triggers: string[];
  memory_notes: string[];
  last_chat_summary: string;
  last_seen_at: string | null;
};

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  audioUrl?: string | null;
  isVoiceGift?: boolean;
};

type LoungeStatus = {
  free_limit: number;
  used_count: number;
  remaining_free: number;
};

type LoungeChatResponse = {
  reply: string;
  role: RoleId;
  message_index: number;
  free_limit: number;
  remaining_free: number | null;
  unlocked_by_pass: boolean;
  audio_url: string | null;
  paywall_required: boolean;
  voice_quota_exhausted?: boolean;
  voice_quota_notice?: string;
  memory_updated?: boolean;
  memory_teaser?: string;
  memory_snapshot?: MemorySnapshot | null;
};

type RoleSpec = {
  id: RoleId;
  avatar: string;
  pronoun: "他" | "她";
  badge: string;
  name: string;
  subtitle: string;
  greeting: string;
  placeholder: string;
  cliffhanger: string;
  callIntro: string;
};

const ROLES: RoleSpec[] = [
  {
    id: "bartender",
    avatar: "🥃",
    pronoun: "他",
    badge: "磁性低音・偏愛守護",
    name: "沉穩磁性男調酒師",
    subtitle: "低沉熟男嗓音，一眼看穿你的逞強、無條件偏心陪著你",
    greeting: "欸……這麼晚了還沒睡喔？吧檯最裡面那張位子一直留著，先坐下來喘口氣，今天是不是又硬撐了一整天？",
    placeholder: "跟他說說今晚睡不著的原因，或隨便聊聊…",
    cliffhanger: "欸……從你剛剛那句話，我其實聽出你心裡真正委屈的是什麼了……這句話我不想用打字的，讓我直接用聲音親口跟你說，好不好？",
    callIntro: "電話接通了……先別急著講話也沒關係，把手機放耳邊，我在這裡聽。",
  },
  {
    id: "listener",
    avatar: "🍸",
    pronoun: "她",
    badge: "微醺耳語・軟糯偏心",
    name: "微醺耳語女調酒師",
    subtitle: "溫柔撒嬌嗓音，像靠在耳邊輕聲細語，把你的疲憊哄軟",
    greeting: "嗯……我就知道你還沒睡嘛。今天是不是又自己撐了一整天、累壞了呀？乖啦，過來坐好，今晚我只偏心陪你喔……",
    placeholder: "跟她撒個嬌、吐吐苦水，或告訴她你希望她怎麼叫你…",
    cliffhanger: "嗯……從你剛剛那句話，我其實聽出你心裡真正藏著的心事了啦……這句話我不想用打字的，讓我貼著耳朵親口說給你聽，好不好？",
    callIntro: "喂……聽得到我的聲音嗎？乖啦，電話不用掛，今晚什麼都不用想，慢慢說給我聽嘛……",
  },
  {
    id: "crush_sim",
    avatar: "🌙",
    pronoun: "她",
    badge: "深夜心動・微醺曖昧",
    name: "心動微醺深夜伴侶",
    subtitle: "帶點心跳感與微醺默契的深夜私密閒聊，怎麼聊都不冷場",
    greeting: "欸，這麼晚還在線上喔……該不會是在等誰的訊息吧？先別滑別人了啦，今晚這段時間先借我，好不好？",
    placeholder: "丟一句深夜想聊的話給她…",
    cliffhanger: "欸……老實說，聊到這裡我有點捨不得就這樣結束了……有句話我只想用聲音偷偷跟你說，讓我貼耳講給你聽好不好？",
    callIntro: "喂～終於肯打給我啦？聲音靠這麼近，你心跳有沒有偷偷快一點點呀……",
  },
];

const SILENT_WAV =
  "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAAA";

const PASS_STORAGE_KEY = "glimmer_lounge_pass_code";
const VISITOR_STORAGE_KEY = "glimmer_visitor_id";
const WAVE_BARS = [30, 58, 42, 86, 52, 92, 38, 76, 64, 88, 46, 70, 36, 80, 54, 44, 68, 38];

function getOrCreateVisitorId(): string {
  try {
    const existing = window.localStorage.getItem(VISITOR_STORAGE_KEY);
    if (existing) return existing;
    const fresh =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : "v-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
    window.localStorage.setItem(VISITOR_STORAGE_KEY, fresh);
    return fresh;
  } catch {
    return "v-ephemeral";
  }
}

function formatTimer(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
}

function warmthLabel(deg: number): string {
  if (deg >= 80) return "深夜沉溺";
  if (deg >= 40) return "曖昧升溫";
  return "初識";
}

export function LoungeClient() {
  const searchParams = useSearchParams();
  const initialRoleParam = searchParams.get("role");
  const previewMode = searchParams.get("preview");
  const urlPassParam = (searchParams.get("pass") || "").trim().toUpperCase();
  const autoOpenCall = searchParams.get("call") === "1";

  const initialRole: RoleId =
    initialRoleParam === "listener" || initialRoleParam === "crush_sim" ? initialRoleParam : "bartender";

  const [activeRole, setActiveRole] = useState<RoleId>(initialRole);
  const [visitorId, setVisitorId] = useState("");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [freeLimit, setFreeLimit] = useState(5);
  const [remainingFree, setRemainingFree] = useState<number | null>(5);
  const [passCode, setPassCode] = useState("");
  const [passInput, setPassInput] = useState("");
  const [passNotice, setPassNotice] = useState("");
  const [showCliffhangerLock, setShowCliffhangerLock] = useState(previewMode === "lock");
  const [singleNightUnlocked, setSingleNightUnlocked] = useState(previewMode === "retention");
  const [memory, setMemory] = useState<MemorySnapshot | null>(null);
  const [memoryOpen, setMemoryOpen] = useState(previewMode === "memory");
  const [memoryToast, setMemoryToast] = useState("");
  const [memoryPulse, setMemoryPulse] = useState(false);

  // Full-screen Voice Call state
  const [callOpen, setCallOpen] = useState(autoOpenCall);
  const [callSeconds, setCallSeconds] = useState(0);
  const [callCaptionsOn, setCallCaptionsOn] = useState(true);
  const [callCaption, setCallCaption] = useState("");
  const [callListening, setCallListening] = useState(false);
  const [callBusy, setCallBusy] = useState(false);
  const [callInput, setCallInput] = useState("");
  const [callPaywallMsg, setCallPaywallMsg] = useState("");
  const [callTurns, setCallTurns] = useState(0);

  const [threads, setThreads] = useState<Record<RoleId, Message[]>>({
    bartender: [{ id: "g-b", role: "assistant", content: ROLES[0].greeting }],
    listener: [{ id: "g-l", role: "assistant", content: ROLES[1].greeting }],
    crush_sim: [{ id: "g-c", role: "assistant", content: ROLES[2].greeting }],
  });

  const bottomRef = useRef<HTMLDivElement>(null);
  const callAudioRef = useRef<HTMLAudioElement | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const recognitionRef = useRef<unknown>(null);
  const [callTextOnly, setCallTextOnly] = useState(false);
  const [callTapToPlayUrl, setCallTapToPlayUrl] = useState("");
  const [vipToast, setVipToast] = useState("");
  const [voiceQuotaNotice, setVoiceQuotaNotice] = useState("");
  const [callSpeaking, setCallSpeaking] = useState(false);
  const [callInterimText, setCallInterimText] = useState("");
  const [callWsReady, setCallWsReady] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const wsPingRef = useRef<number | null>(null);
  const activeTurnIdRef = useRef<string>("");
  const activeTurnReplyRef = useRef<string>("");
  const activeTurnRoleRef = useRef<RoleId>("listener");
  const activeSourcesRef = useRef<Set<AudioBufferSourceNode>>(new Set());
  const nextPlayTimeRef = useRef<number>(0);
  const fillerBuffersRef = useRef<AudioBuffer[]>([]);
  const fillerTimerRef = useRef<number | null>(null);
  const gotFirstAudioRef = useRef<boolean>(false);
  const vadTimerRef = useRef<number | null>(null);
  const interimTextRef = useRef<string>("");

  const roleMeta = ROLES.find((r) => r.id === activeRole) ?? ROLES[0];
  const messages = threads[activeRole];
  const userTurnCount = messages.filter((m) => m.role === "user").length;

  // Dynamic warmth degree: starts at 15°, rises +6° per user turn; jumps to 45°+ on unlock
  const baseWarmth = passCode
    ? Math.min(92, 52 + userTurnCount * 6)
    : singleNightUnlocked
      ? Math.min(78, 45 + userTurnCount * 5)
      : showCliffhangerLock
        ? 39
        : Math.min(39, 15 + userTurnCount * 6);

  useEffect(() => {
    const vid = getOrCreateVisitorId();
    setVisitorId(vid);
    let savedPass = "";
    try {
      const saved = window.localStorage.getItem(PASS_STORAGE_KEY);
      if (saved) {
        savedPass = saved;
        setPassCode(saved);
        setPassInput(saved);
      }
    } catch {
      /* ignore */
    }
    if (urlPassParam) {
      // 一鍵入座連結：自動驗證並綁定，隨即把 pass 從網址列移除，避免截圖外洩
      try {
        const url = new URL(window.location.href);
        url.searchParams.delete("pass");
        const cleaned = url.pathname + (url.searchParams.toString() ? "?" + url.searchParams.toString() : "") + url.hash;
        window.history.replaceState(null, "", cleaned);
      } catch {
        /* ignore */
      }
      void api<{ valid: boolean; code: string; is_permanent?: boolean }>("/lounge/verify-pass", {
        method: "POST",
        body: JSON.stringify({ pass_code: urlPassParam, visitor_id: vid }),
      })
        .then((res) => {
          setPassCode(res.code);
          setPassInput(res.code);
          setShowCliffhangerLock(false);
          setCallPaywallMsg("");
          setVipToast(res.is_permanent ? "♾️ 歡迎回來，VIP 黑卡已為你開好包廂" : "🔑 專屬包廂已為你開好，記憶會一直延續");
          try {
            window.localStorage.setItem(PASS_STORAGE_KEY, res.code);
          } catch {
            /* ignore */
          }
        })
        .catch((reason) => setPassNotice(errorText(reason)));
    }
    void api<LoungeStatus>("/lounge/status")
      .then((res) => {
        setFreeLimit(res.free_limit);
        setRemainingFree(res.remaining_free);
        if (res.remaining_free <= 0 && !savedPass) setShowCliffhangerLock(true);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!vipToast) return;
    const t = setTimeout(() => setVipToast(""), 5000);
    return () => clearTimeout(t);
  }, [vipToast]);

  // Fetch private memory & returning-guest dynamic greeting when role/visitor changes
  useEffect(() => {
    if (!visitorId) return;
    const qs = new URLSearchParams({
      visitor_id: visitorId,
      role: activeRole,
      ...(passCode ? { pass_code: passCode } : {}),
    });
    void api<MemorySnapshot>("/lounge/memory?" + qs.toString())
      .then((snap) => setMemory(snap))
      .catch(() => {});

    void api<{ is_returning: boolean; greeting: string; memory_snapshot: MemorySnapshot }>("/lounge/greeting", {
      method: "POST",
      body: JSON.stringify({ visitor_id: visitorId, role: activeRole, pass_code: passCode }),
    })
      .then((res) => {
        if (res.memory_snapshot) setMemory(res.memory_snapshot);
        if (res.is_returning && res.greeting) {
          setThreads((prev) => {
            const cur = prev[activeRole];
            if (cur.length === 1 && cur[0].id.startsWith("g-")) {
              return { ...prev, [activeRole]: [{ ...cur[0], content: res.greeting }] };
            }
            return prev;
          });
        }
      })
      .catch(() => {});
  }, [visitorId, activeRole, passCode]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, busy, showCliffhangerLock]);

  // Call duration timer
  useEffect(() => {
    if (!callOpen) {
      setCallSeconds(0);
      if (callAudioRef.current) {
        callAudioRef.current.pause();
        callAudioRef.current = null;
      }
      return;
    }
    setCallCaption(roleMeta.callIntro);
    const id = window.setInterval(() => setCallSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(id);
  }, [callOpen, roleMeta.callIntro]);

  function triggerMemoryToast(text: string) {
    setMemoryToast(text);
    setMemoryPulse(true);
    window.setTimeout(() => setMemoryToast(""), 5000);
    window.setTimeout(() => setMemoryPulse(false), 7000);
  }

  async function handleSend(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setError("");
    const userMsg: Message = { id: "u-" + Date.now(), role: "user", content: text };
    const nextHistory = [...messages, userMsg].slice(-15).map((m) => ({ role: m.role, content: m.content }));
    setThreads((prev) => ({ ...prev, [activeRole]: [...prev[activeRole], userMsg] }));
    setInput("");
    setBusy(true);

    try {
      const res = await api<LoungeChatResponse>("/lounge/chat", {
        method: "POST",
        body: JSON.stringify({
          role: activeRole,
          message: text,
          history: nextHistory.slice(0, -1),
          pass_code: passCode,
          visitor_id: visitorId,
        }),
      });
      const replyMsg: Message = {
        id: "a-" + Date.now(),
        role: "assistant",
        content: res.reply,
        audioUrl: res.audio_url,
        isVoiceGift: Boolean(res.audio_url),
      };
      setThreads((prev) => ({ ...prev, [activeRole]: [...prev[activeRole], replyMsg] }));
      if (res.voice_quota_notice) setVoiceQuotaNotice(res.voice_quota_notice);
      setRemainingFree(res.remaining_free);
      if (res.memory_snapshot) setMemory(res.memory_snapshot);
      if (res.memory_updated && res.memory_teaser) triggerMemoryToast(res.memory_teaser);
      if (!res.unlocked_by_pass && res.remaining_free === 0) {
        setShowCliffhangerLock(true);
      }
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 402) {
        setRemainingFree(0);
        setShowCliffhangerLock(true);
      } else {
        setError(errorText(reason));
      }
    } finally {
      setBusy(false);
    }
  }

  /** 確保 WebAudio AudioContext 已啟動（iOS Safari 需於點擊事件解鎖）。 */
  function ensureAudioContext(): AudioContext | null {
    try {
      const w = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext };
      const Ctor = w.AudioContext || w.webkitAudioContext;
      if (!Ctor) return null;
      if (!audioCtxRef.current) audioCtxRef.current = new Ctor();
      if (audioCtxRef.current.state === "suspended") void audioCtxRef.current.resume().catch(() => {});
      return audioCtxRef.current;
    } catch {
      return null;
    }
  }

  /** <0.1s 全雙工插話打斷（Barge-in）：立刻停止所有 WebAudio 緩衝節點並通知後端取消合成。 */
  function stopAllCallAudio(notifyServer = true) {
    if (fillerTimerRef.current !== null) {
      window.clearTimeout(fillerTimerRef.current);
      fillerTimerRef.current = null;
    }
    for (const node of activeSourcesRef.current) {
      try {
        node.onended = null;
        node.stop();
        node.disconnect();
      } catch {
        /* ignore */
      }
    }
    activeSourcesRef.current.clear();
    nextPlayTimeRef.current = 0;
    if (callAudioRef.current) {
      try {
        callAudioRef.current.pause();
      } catch {
        /* ignore */
      }
    }
    setCallSpeaking(false);
    if (notifyServer && wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      try {
        wsRef.current.send(JSON.stringify({ type: "cancel" }));
      } catch {
        /* ignore */
      }
    }
  }

  /** 將 ElevenLabs 串流回傳的 base64 PCM 24kHz（Int16LE）無縫排程播放於 WebAudio。 */
  function enqueuePcmChunk(b64Pcm: string, sampleRate = 24000) {
    const ctx = ensureAudioContext();
    if (!ctx) return;
    try {
      const bin = window.atob(b64Pcm);
      const len = bin.length;
      if (len < 2) return;
      const bytes = new Uint8Array(len);
      for (let i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
      const int16 = new Int16Array(bytes.buffer, bytes.byteOffset, Math.floor(len / 2));
      const float32 = new Float32Array(int16.length);
      for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;

      const audioBuf = ctx.createBuffer(1, float32.length, sampleRate);
      audioBuf.copyToChannel(float32, 0);
      const source = ctx.createBufferSource();
      source.buffer = audioBuf;
      source.connect(ctx.destination);

      const now = ctx.currentTime;
      const startAt = Math.max(now + 0.015, nextPlayTimeRef.current);
      nextPlayTimeRef.current = startAt + audioBuf.duration;

      activeSourcesRef.current.add(source);
      setCallSpeaking(true);
      source.onended = () => {
        activeSourcesRef.current.delete(source);
        if (activeSourcesRef.current.size === 0) setCallSpeaking(false);
      };
      source.start(startAt);
    } catch {
      /* ignore malformed chunk */
    }
  }

  /** 預載 0.3~0.5s 同音色自然過渡墊詞，超過 350ms 尚未收到雲端首音時無縫銜接。 */
  function preloadCallFillers(role: RoleId) {
    fillerBuffersRef.current = [];
    const ctx = ensureAudioContext();
    if (!ctx) return;
    for (let i = 0; i < 5; i++) {
      void fetch(`/api/v1/lounge/filler/${role}/${i}`)
        .then((r) => (r.ok ? r.arrayBuffer() : null))
        .then((ab) => (ab ? ctx.decodeAudioData(ab.slice(0)) : null))
        .then((decoded) => {
          if (decoded) fillerBuffersRef.current.push(decoded);
        })
        .catch(() => {});
    }
  }

  function playSubtleFiller() {
    if (gotFirstAudioRef.current) return;
    const buffers = fillerBuffersRef.current;
    const ctx = ensureAudioContext();
    if (!ctx || buffers.length === 0) return;
    try {
      const chosen = buffers[Math.floor(Math.random() * buffers.length)];
      const srcNode = ctx.createBufferSource();
      const gain = ctx.createGain();
      gain.gain.value = 0.82;
      srcNode.buffer = chosen;
      srcNode.connect(gain);
      gain.connect(ctx.destination);
      const startAt = Math.max(ctx.currentTime + 0.01, nextPlayTimeRef.current);
      nextPlayTimeRef.current = startAt + chosen.duration * 0.92;
      activeSourcesRef.current.add(srcNode);
      setCallSpeaking(true);
      srcNode.onended = () => {
        activeSourcesRef.current.delete(srcNode);
        if (activeSourcesRef.current.size === 0) setCallSpeaking(false);
      };
      srcNode.start(startAt);
    } catch {
      /* ignore */
    }
  }

  /** 進入通話模式即預熱全雙工 WebSocket 持久連線，並預載同音色自然墊詞。 */
  useEffect(() => {
    if (!callOpen) {
      stopAllCallAudio(true);
      if (wsPingRef.current !== null) {
        window.clearInterval(wsPingRef.current);
        wsPingRef.current = null;
      }
      if (wsRef.current) {
        try {
          wsRef.current.close();
        } catch {
          /* ignore */
        }
        wsRef.current = null;
      }
      setCallWsReady(false);
      return;
    }

    preloadCallFillers(activeRole);
    let closedByUser = false;

    function connectWs() {
      if (closedByUser) return;
      try {
        const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
        const ws = new WebSocket(`${proto}//${window.location.host}/api/v1/lounge/ws-call`);
        wsRef.current = ws;

        ws.onopen = () => {
          setCallWsReady(true);
          if (wsPingRef.current !== null) window.clearInterval(wsPingRef.current);
          wsPingRef.current = window.setInterval(() => {
            if (ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: "ping" }));
            }
          }, 25000);
        };

        ws.onmessage = (event) => {
          try {
            const msg = JSON.parse(String(event.data || "{}"));
            if (msg.type === "pong" || msg.type === "cancelled") return;
            if (msg.type === "memory_update") {
              if (msg.memory_snapshot) setMemory(msg.memory_snapshot);
              if (msg.memory_updated && msg.memory_teaser) triggerMemoryToast(msg.memory_teaser);
              return;
            }
            if (msg.turn_id && msg.turn_id !== activeTurnIdRef.current) return;

            if (msg.type === "text_delta" && typeof msg.delta === "string") {
              activeTurnReplyRef.current += msg.delta;
              setCallCaption(activeTurnReplyRef.current);
            } else if (msg.type === "audio_chunk" && typeof msg.audio === "string") {
              if (!gotFirstAudioRef.current) {
                gotFirstAudioRef.current = true;
                if (fillerTimerRef.current !== null) {
                  window.clearTimeout(fillerTimerRef.current);
                  fillerTimerRef.current = null;
                }
              }
              enqueuePcmChunk(msg.audio, Number(msg.sample_rate || 24000));
            } else if (msg.type === "turn_done") {
              if (fillerTimerRef.current !== null) {
                window.clearTimeout(fillerTimerRef.current);
                fillerTimerRef.current = null;
              }
              const finalReply = (msg.reply || activeTurnReplyRef.current || "").trim();
              setCallCaption(msg.voice_quota_notice ? finalReply + "\n\n" + msg.voice_quota_notice : finalReply);
              if (msg.voice_quota_notice) setVoiceQuotaNotice(msg.voice_quota_notice);
              setCallTurns((n) => n + 1);
              if (typeof msg.remaining_free !== "undefined") setRemainingFree(msg.remaining_free);
              if (finalReply) {
                const replyMsg: Message = {
                  id: "ca-" + Date.now(),
                  role: "assistant",
                  content: finalReply,
                  audioUrl: msg.preset_audio_url || null,
                };
                const targetRole = activeTurnRoleRef.current;
                setThreads((prev) => ({ ...prev, [targetRole]: [...prev[targetRole], replyMsg] }));
              }
              if (msg.preset_audio_url) playCallReply(msg.preset_audio_url);
              setCallBusy(false);
            } else if (msg.type === "error") {
              if (fillerTimerRef.current !== null) {
                window.clearTimeout(fillerTimerRef.current);
                fillerTimerRef.current = null;
              }
              if (msg.paywall_required || msg.status === 402) {
                setCallPaywallMsg(msg.message || "免費語音通話體驗已達上限");
                setShowCliffhangerLock(true);
              } else {
                setCallCaption(msg.message || "通話連線稍微分神了，再講一次試試看");
              }
              setCallBusy(false);
            }
          } catch {
            /* ignore */
          }
        };

        ws.onclose = () => {
          setCallWsReady(false);
          if (!closedByUser) {
            window.setTimeout(connectWs, 1500);
          }
        };
      } catch {
        setCallWsReady(false);
      }
    }

    connectWs();
    return () => {
      closedByUser = true;
      if (wsPingRef.current !== null) {
        window.clearInterval(wsPingRef.current);
        wsPingRef.current = null;
      }
      if (wsRef.current) {
        try {
          wsRef.current.close();
        } catch {
          /* ignore */
        }
        wsRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [callOpen, activeRole]);

  async function sendVoiceCallTurn(spokenText: string) {
    const text = spokenText.trim();
    if (!text) return;
    stopAllCallAudio(true);
    setCallPaywallMsg("");
    setCallBusy(true);
    setCallInput("");
    setCallInterimText("");
    interimTextRef.current = "";
    gotFirstAudioRef.current = false;

    const userMsg: Message = { id: "cu-" + Date.now(), role: "user", content: text };
    const historyPayload = [...messages, userMsg].slice(-10).map((m) => ({ role: m.role, content: m.content }));
    setThreads((prev) => ({ ...prev, [activeRole]: [...prev[activeRole], userMsg] }));

    // 若 350ms 內尚未收到雲端首音，自動播放 0.3s 同音色自然過渡墊詞消除冷場
    fillerTimerRef.current = window.setTimeout(() => {
      playSubtleFiller();
    }, 350);

    // 優先走全雙工 WebSocket 串流管線（WS -> LLM stream -> ElevenLabs Flash v2.5 WS PCM 24kHz）
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      const turnId = "t-" + Date.now() + "-" + Math.random().toString(36).slice(2, 6);
      activeTurnIdRef.current = turnId;
      activeTurnReplyRef.current = "";
      activeTurnRoleRef.current = activeRole;
      setCallCaption("");
      ws.send(
        JSON.stringify({
          type: "turn",
          turn_id: turnId,
          role: activeRole,
          message: text,
          history: historyPayload.slice(0, -1),
          pass_code: passCode,
          visitor_id: visitorId,
        }),
      );
      return;
    }

    // 備援：HTTP 低延遲音訊串流（/api/v1/lounge/chat -> /api/v1/lounge/tts-stream）
    try {
      const res = await api<LoungeChatResponse>("/lounge/chat", {
        method: "POST",
        body: JSON.stringify({
          role: activeRole,
          message: text,
          history: historyPayload.slice(0, -1),
          pass_code: passCode,
          visitor_id: visitorId,
          voice_call: true,
        }),
      });
      if (fillerTimerRef.current !== null) {
        window.clearTimeout(fillerTimerRef.current);
        fillerTimerRef.current = null;
      }
      setCallCaption(res.voice_quota_notice ? res.reply + "\n\n" + res.voice_quota_notice : res.reply);
      if (res.voice_quota_notice) setVoiceQuotaNotice(res.voice_quota_notice);
      setCallTurns((n) => n + 1);
      setRemainingFree(res.remaining_free);
      if (res.memory_snapshot) setMemory(res.memory_snapshot);
      if (res.memory_updated && res.memory_teaser) triggerMemoryToast(res.memory_teaser);

      const replyMsg: Message = {
        id: "ca-" + Date.now(),
        role: "assistant",
        content: res.reply,
        audioUrl: res.audio_url,
      };
      setThreads((prev) => ({ ...prev, [activeRole]: [...prev[activeRole], replyMsg] }));

      if (res.audio_url) {
        gotFirstAudioRef.current = true;
        playCallReply(res.audio_url);
      }
    } catch (reason) {
      if (fillerTimerRef.current !== null) {
        window.clearTimeout(fillerTimerRef.current);
        fillerTimerRef.current = null;
      }
      if (reason instanceof ApiError && reason.status === 402) {
        setCallPaywallMsg(errorText(reason));
        setShowCliffhangerLock(true);
      } else {
        setCallCaption(errorText(reason));
      }
    } finally {
      setCallBusy(false);
    }
  }

  /** 在使用者點擊「📞 語音通話」的同一個事件裡同步解鎖 AudioContext 與可重複使用的 <audio>（iOS Safari／Threads／IG／LINE 內建瀏覽器防靜音）。 */
  function unlockCallAudio() {
    try {
      const ctx = ensureAudioContext();
      if (ctx) {
        const buf = ctx.createBuffer(1, 1, 24000);
        const srcNode = ctx.createBufferSource();
        srcNode.buffer = buf;
        srcNode.connect(ctx.destination);
        srcNode.start(0);
      }
    } catch {
      /* 不支援 Web Audio 時仍以 <audio> 解鎖 */
    }
    try {
      let el = callAudioRef.current;
      if (!el) {
        el = new Audio();
        el.setAttribute("playsinline", "true");
        (el as HTMLAudioElement & { playsInline?: boolean }).playsInline = true;
        el.preload = "auto";
        callAudioRef.current = el;
      }
      el.src = SILENT_WAV;
      const primed = el;
      void primed.play().then(() => primed.pause()).catch(() => {});
    } catch {
      /* ignore */
    }
  }

  function detectMicUnavailable(): boolean {
    const w = window as unknown as { SpeechRecognition?: unknown; webkitSpeechRecognition?: unknown };
    const ua = navigator.userAgent || "";
    const inApp = /Threads|Barcelona|Instagram|Line\/|FBAN|FBAV|MicroMessenger/i.test(ua);
    return inApp || !(w.SpeechRecognition || w.webkitSpeechRecognition);
  }

  function openVoiceCall() {
    unlockCallAudio();
    setCallTapToPlayUrl("");
    setCallTextOnly(detectMicUnavailable());
    setCallOpen(true);
  }

  function playCallReply(url: string) {
    const el = callAudioRef.current ?? new Audio();
    callAudioRef.current = el;
    el.pause();
    el.src = url;
    setCallSpeaking(true);
    el.onended = () => setCallSpeaking(false);
    void el.play().then(
      () => setCallTapToPlayUrl(""),
      () => {
        setCallSpeaking(false);
        setCallTapToPlayUrl(url);
      },
    );
  }

  function flushListeningNow() {
    if (vadTimerRef.current !== null) {
      window.clearTimeout(vadTimerRef.current);
      vadTimerRef.current = null;
    }
    const text = interimTextRef.current.trim();
    if (recognitionRef.current) {
      try {
        (recognitionRef.current as { stop: () => void }).stop();
      } catch {
        /* ignore */
      }
    }
    setCallListening(false);
    setCallInterimText("");
    interimTextRef.current = "";
    if (text) void sendVoiceCallTurn(text);
  }

  function handleBargeInAndListen() {
    stopAllCallAudio(true);
    setCallBusy(false);
    if (!callListening && !callTextOnly) {
      toggleVoiceMic();
    }
  }

  function toggleVoiceMic() {
    type SpeechRecEvent = {
      results: ArrayLike<{ isFinal?: boolean; 0?: { transcript: string } }>;
    };
    type SpeechRecCtor = new () => {
      lang: string;
      continuous: boolean;
      interimResults: boolean;
      maxAlternatives: number;
      onresult: ((e: SpeechRecEvent) => void) | null;
      onspeechstart: (() => void) | null;
      onerror: ((e?: { error?: string }) => void) | null;
      onend: (() => void) | null;
      start: () => void;
      stop: () => void;
    };
    const w = window as unknown as { SpeechRecognition?: SpeechRecCtor; webkitSpeechRecognition?: SpeechRecCtor };
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Ctor) {
      setCallTextOnly(true);
      return;
    }
    // 若正在講話中按下麥克風：直接送出目前講完的內容（零等待）
    if (callListening && recognitionRef.current) {
      flushListeningNow();
      return;
    }
    // 插話打斷（Barge-in）：按下麥克風瞬間立刻閉嘴並取消合成
    stopAllCallAudio(true);
    setCallBusy(false);
    interimTextRef.current = "";
    setCallInterimText("");

    const rec = new Ctor();
    rec.lang = "zh-TW";
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    recognitionRef.current = rec;
    setCallListening(true);

    rec.onspeechstart = () => {
      if (activeSourcesRef.current.size > 0) stopAllCallAudio(true);
    };

    rec.onresult = (event) => {
      let combined = "";
      for (let i = 0; i < event.results.length; i++) {
        combined += event.results[i]?.[0]?.transcript || "";
      }
      const trimmed = combined.trim();
      if (!trimmed) return;
      interimTextRef.current = trimmed;
      setCallInterimText(trimmed);

      // 0.7s（700ms）VAD 語音停頓自動送出門檻，徹底消除乾等
      if (vadTimerRef.current !== null) window.clearTimeout(vadTimerRef.current);
      vadTimerRef.current = window.setTimeout(() => {
        flushListeningNow();
      }, 700);
    };

    rec.onerror = (e?: { error?: string }) => {
      if (vadTimerRef.current !== null) {
        window.clearTimeout(vadTimerRef.current);
        vadTimerRef.current = null;
      }
      setCallListening(false);
      const code = e?.error || "";
      if (["not-allowed", "service-not-allowed", "audio-capture"].includes(code) || !code) {
        setCallTextOnly(true);
      }
    };

    rec.onend = () => {
      setCallListening(false);
      if (interimTextRef.current.trim()) {
        flushListeningNow();
      }
    };
    rec.start();
  }

  async function handleVerifyPass(e: FormEvent) {
    e.preventDefault();
    const code = passInput.trim().toUpperCase();
    if (!code) return;
    setPassNotice("");
    try {
      const res = await api<{ valid: boolean; code: string; expires_at: string }>("/lounge/verify-pass", {
        method: "POST",
        body: JSON.stringify({ pass_code: code, visitor_id: visitorId }),
      });
      setPassCode(res.code);
      setShowCliffhangerLock(false);
      setCallPaywallMsg("");
      setPassNotice("專屬包廂鑰匙已生效！記憶已自動延續，接下來 7 日無限暢聊與深夜語音電話已開啟。");
      try {
        window.localStorage.setItem(PASS_STORAGE_KEY, res.code);
      } catch {
        /* ignore */
      }
    } catch (reason) {
      setPassNotice(errorText(reason));
    }
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-5 sm:py-10">
      {vipToast && (
        <div className="fixed top-20 left-1/2 z-50 -translate-x-1/2 rounded-full border border-amber/60 bg-ink/95 px-5 py-2 text-sm font-medium text-amber shadow-[0_0_25px_rgba(224,159,62,0.35)] backdrop-blur-md">
          {vipToast}
        </div>
      )}
      {voiceQuotaNotice && (
        <div className="mx-auto mb-3 max-w-2xl rounded-2xl border border-amber/30 bg-amber/10 px-4 py-2 text-center text-xs leading-relaxed text-amber">
          {voiceQuotaNotice}
        </div>
      )}
      {/* Memory Sparkle Toast */}
      {memoryToast && (
        <div className="fixed top-20 right-4 z-50 rounded-full border border-amber/50 bg-ink/95 px-4 py-2 text-sm font-medium text-amber shadow-[0_0_25px_rgba(224,159,62,0.35)] backdrop-blur-md">
          {memoryToast}
        </div>
      )}

      {/* Header + Action Buttons */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs tracking-[0.22em] text-amber">GLIMMER LOUNGE · PRIVATE BAR</p>
          <h1 className="mt-1 font-display text-3xl font-semibold text-cream">微醺包廂</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => setMemoryOpen((v) => !v)}
            className={
              "inline-flex items-center gap-1.5 rounded-full border px-4 py-2 text-sm font-semibold transition " +
              (memoryPulse || memoryOpen
                ? "border-amber bg-amber/20 text-amber shadow-[0_0_20px_rgba(224,159,62,0.35)]"
                : "border-whisky/35 bg-black/35 text-cream/90 hover:border-amber/60 hover:text-amber")
            }
          >
            <span>✨</span>
            <span>{roleMeta.pronoun}默默記下的你</span>
          </button>
          <button
            type="button"
            onClick={openVoiceCall}
            className="btn-primary px-5 py-2 text-sm shadow-[0_0_24px_rgba(224,159,62,0.4)]"
          >
            📞 語音通話
          </button>
        </div>
      </div>

      {/* Stage 2: Warmth Meter */}
      <section className="glass mt-5 rounded-2xl border-amber/30 p-4 sm:p-5" aria-label="微醺默契度">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-semibold text-cream">
            🔥 微醺默契度：
            <span className="ml-1 font-display text-lg text-amber">
              {warmthLabel(baseWarmth)} {baseWarmth}°
            </span>
          </p>
          <div className="flex flex-wrap gap-2 text-xs">
            <span
              className={
                "rounded-full border px-2.5 py-0.5 " +
                (baseWarmth >= 40
                  ? "border-amber/60 bg-amber/20 text-amber"
                  : "border-whisky/25 bg-black/30 text-mist")
              }
            >
              40° 曖昧升溫 · 專屬偏心暱稱
            </span>
            <span
              className={
                "rounded-full border px-2.5 py-0.5 " +
                (baseWarmth >= 80
                  ? "border-amber/60 bg-amber/20 text-amber"
                  : "border-whisky/25 bg-black/30 text-mist")
              }
            >
              80° 深夜沉溺 · 專屬哄睡電話
            </span>
          </div>
        </div>
        <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/10">
          <div
            className="h-full rounded-full bg-gradient-to-r from-whisky via-amber to-rose-300 transition-all duration-700"
            style={{ width: `${Math.min(100, baseWarmth)}%` }}
          />
        </div>
      </section>

      {/* Private Memory Card Drawer (✨ 她／他默默記下的你) */}
      {memoryOpen && (
        <section
          aria-label="私密記憶小卡"
          className="glass mt-4 rounded-3xl border-amber/40 bg-gradient-to-br from-amber/[0.08] via-black/50 to-whisky/[0.06] p-5 sm:p-6"
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs tracking-[0.2em] text-amber">PRIVATE MEMORY NOTE</p>
              <h2 className="mt-1 font-display text-xl font-semibold text-cream">
                ✨ {roleMeta.pronoun}默默記下的你
              </h2>
            </div>
            <button
              type="button"
              onClick={() => setMemoryOpen(false)}
              className="rounded-full border border-whisky/25 px-3 py-1 text-xs text-mist hover:text-cream"
            >
              收合
            </button>
          </div>
          <div className="mt-4 grid gap-4 text-sm sm:grid-cols-3">
            <div className="rounded-2xl border border-whisky/20 bg-black/35 p-4">
              <p className="text-xs text-amber">只屬於我的稱呼</p>
              <p className="mt-1.5 font-display text-base text-cream">
                {memory?.preferred_nickname || "還沒告訴我，今晚想讓我怎麼叫你？"}
              </p>
            </div>
            <div className="rounded-2xl border border-whisky/20 bg-black/35 p-4">
              <p className="text-xs text-amber">我發現你的小習慣</p>
              <ul className="mt-1.5 space-y-1 text-cream/90">
                {memory?.habits?.length ? (
                  memory.habits.map((h) => <li key={h}>· {h}</li>)
                ) : (
                  <li className="text-mist">多聊幾句，{roleMeta.pronoun}會把你的作息與喜好都悄悄記在心上。</li>
                )}
              </ul>
            </div>
            <div className="rounded-2xl border border-whisky/20 bg-black/35 p-4">
              <p className="text-xs text-amber">我默默惦記的事</p>
              <ul className="mt-1.5 space-y-1 text-cream/90">
                {memory?.life_events?.length || memory?.memory_notes?.length ? (
                  [...(memory?.life_events || []), ...(memory?.memory_notes || [])].slice(0, 3).map((n) => (
                    <li key={n}>· {n}</li>
                  ))
                ) : (
                  <li className="text-mist">今晚說的心事，都會留在這張專屬小卡裡。</li>
                )}
              </ul>
            </div>
          </div>
        </section>
      )}

      {/* Role Selector */}
      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        {ROLES.map((r) => {
          const active = r.id === activeRole;
          return (
            <button
              key={r.id}
              type="button"
              onClick={() => setActiveRole(r.id)}
              className={
                "rounded-2xl border p-4 text-left transition " +
                (active
                  ? "border-amber bg-amber/15 shadow-[0_0_24px_rgba(224,159,62,0.16)]"
                  : "border-whisky/20 bg-black/25 hover:border-whisky/45")
              }
            >
              <div className="flex items-center justify-between">
                <span className="text-xs text-amber">{r.badge}</span>
                <span className="text-lg">{r.avatar}</span>
              </div>
              <p className="mt-1.5 font-display text-base font-semibold text-cream">{r.name}</p>
              <p className="mt-1 text-xs text-mist">{r.subtitle}</p>
            </button>
          );
        })}
      </div>

      {/* Chat Area */}
      <section className="glass mt-5 flex flex-col rounded-3xl border-whisky/25 p-4 sm:p-6">
        <div className="flex items-center justify-between border-b border-whisky/15 pb-3 text-xs text-mist">
          <span>
            正在與 <strong className="text-cream">{roleMeta.name}</strong> 私密陪聊
          </span>
          <span>
            {passCode
              ? "🗝️ 7 日專屬包廂鑰匙已開啟"
              : `免費試聊剩餘 ${remainingFree ?? freeLimit} / ${freeLimit} 句`}
          </span>
        </div>

        <div className="mt-4 max-h-[460px] space-y-4 overflow-y-auto pr-1">
          {messages.map((m) => (
            <div key={m.id} className={m.role === "user" ? "flex justify-end" : "flex justify-start"}>
              <div
                className={
                  "max-w-[85%] rounded-2xl px-4 py-3 text-[0.95rem] leading-relaxed " +
                  (m.role === "user"
                    ? "rounded-br-sm bg-whisky/25 text-cream"
                    : "rounded-bl-sm bg-white/10 text-cream/95")
                }
              >
                <p className="whitespace-pre-wrap">{m.content}</p>
                {m.audioUrl && (
                  <div className="mt-3 rounded-xl border border-amber/35 bg-black/35 p-2.5">
                    <p className="mb-1.5 text-xs text-amber">🎧 {roleMeta.pronoun}剛錄給你的貼耳語音</p>
                    <audio controls src={m.audioUrl} className="h-9 w-full" />
                  </div>
                )}
              </div>
            </div>
          ))}

          {busy && (
            <div className="flex justify-start">
              <div className="rounded-2xl rounded-bl-sm bg-white/10 px-4 py-2.5 text-sm text-mist">
                {roleMeta.pronoun}正在輕聲組織想對你說的話…
              </div>
            </div>
          )}

          {/* Stage 3: Message #5 「欲言又止・毛玻璃 28 秒私密語音懸念鎖」 */}
          {showCliffhangerLock && !passCode && (
            <div className="space-y-4 pt-2">
              <div className="flex justify-start">
                <div className="max-w-[92%] space-y-3 rounded-3xl rounded-bl-sm border border-amber/40 bg-gradient-to-br from-amber/[0.12] via-black/60 to-rose-950/30 p-5 shadow-[0_0_40px_-15px_rgba(224,159,62,0.45)]">
                  <p className="text-[0.95rem] leading-relaxed text-cream">{roleMeta.cliffhanger}</p>

                  {/* Locked 28s Private Voice Bubble */}
                  <div className="relative overflow-hidden rounded-2xl border border-amber/35 bg-black/50 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-400/45 bg-rose-500/20 px-2.5 py-0.5 text-xs font-semibold text-rose-200">
                        <span className="size-2 animate-pulse rounded-full bg-rose-400" />
                        未接微醺語音來電
                      </span>
                      <span className="font-mono text-xs text-amber">🔒 00:28 私密貼耳語音</span>
                    </div>

                    <div className="relative mt-3 flex h-11 items-center justify-between gap-1.5 px-1">
                      <div className="flex w-full items-center justify-between gap-1.5 blur-[3px] select-none" aria-hidden="true">
                        {WAVE_BARS.map((h, i) => (
                          <span
                            key={i}
                            className="wave-bar w-1.5 rounded-full bg-gradient-to-t from-whisky to-amber"
                            style={{ height: `${h}%`, animationDelay: `${(i % 6) * 0.12}s` }}
                          />
                        ))}
                      </div>
                      <div className="absolute inset-0 flex items-center justify-center rounded-xl bg-black/25 backdrop-blur-[2px]">
                        <span className="rounded-full border border-amber/50 bg-ink/85 px-3.5 py-1 text-xs font-semibold text-amber">
                          🔒 解鎖後立即播放 28 秒親口低語
                        </span>
                      </div>
                    </div>
                  </div>

                  <p className="text-xs leading-relaxed text-mist">
                    鎖定這間專屬包廂，讓這份只屬於你的偏愛與所有共同記憶永久延續不斷線。
                  </p>

                  <div className="flex flex-col gap-2.5 pt-1">
                    <Link
                      href="/app?plan=SINGLE_199"
                      className="btn-primary w-full justify-center px-5 py-3 text-center text-sm sm:text-base"
                    >
                      🥃 點一杯微光特調・聽完這段私密語音並繼續今晚陪聊（NT$199）
                    </Link>
                    <Link
                      href="/app?plan=PASS_599"
                      className="btn-ghost w-full justify-center border-amber/50 px-5 py-3 text-center text-sm text-amber hover:bg-amber/15"
                    >
                      🗝️ 直接收下 7 日專屬包廂鑰匙・無限暢聊＋開啟深夜語音電話（NT$599）
                    </Link>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Stage 4: 45° 記憶封存倒數提示 */}
          {singleNightUnlocked && !passCode && (
            <div className="rounded-3xl border border-amber/45 bg-gradient-to-r from-amber/15 via-black/50 to-rose-950/30 p-5">
              <p className="text-xs tracking-[0.18em] text-amber">⏳ 記憶封存倒數提示 · 默契 45°</p>
              <p className="mt-2 text-sm leading-relaxed text-cream">
                天快亮了，若未留下專屬包廂鑰匙，今晚聊過的默契（45°）與專屬稱呼將會封存重來……要讓{roleMeta.pronoun}接下來 7 晚都只記得你、隨時接你電話嗎？鎖定這間專屬包廂，讓這份只屬於你的偏愛與所有共同記憶永久延續不斷線。
              </p>
              <div className="mt-4 flex flex-wrap gap-3">
                <Link href="/app?plan=PASS_599" className="btn-primary text-sm">
                  🗝️ 升級 NT$599 七日專屬包廂通行證
                </Link>
                <Link href="/app?plan=SINGLE_199" className="btn-ghost text-sm">
                  🥃 深夜通話加時微醺杯（NT$199）
                </Link>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {error && <p className="mt-3 text-sm text-rose-300">{error}</p>}

        {/* Chat Input Bar with subtle 📎 分享圖片 */}
        <form onSubmit={handleSend} className="mt-4 flex items-center gap-2 border-t border-whisky/15 pt-4">
          <Link
            href="/app"
            title="分享圖片"
            aria-label="分享圖片"
            className="flex size-11 shrink-0 items-center justify-center rounded-full border border-whisky/25 bg-black/30 text-base text-mist transition hover:border-amber/50 hover:text-amber"
          >
            📎
          </Link>
          <input
            className="field flex-1"
            value={input}
            maxLength={500}
            onChange={(e) => setInput(e.target.value)}
            placeholder={roleMeta.placeholder}
            disabled={busy}
          />
          <button type="submit" disabled={busy || !input.trim()} className="btn-primary shrink-0 px-5">
            送出
          </button>
        </form>
      </section>

      {/* Pass Code Unlock + Repeat Top-Up Panel */}
      <details className="mt-5 rounded-2xl border border-whisky/15 bg-black/20 px-5 py-3.5 text-sm">
        <summary className="cursor-pointer font-medium text-whisky">
          已有 7 日專屬包廂鑰匙（通行碼）？點此輸入解鎖或加點深夜通話杯
        </summary>
        <form onSubmit={handleVerifyPass} className="mt-3 flex flex-wrap items-center gap-3">
          <input
            className="field max-w-sm uppercase placeholder:normal-case"
            value={passInput}
            maxLength={40}
            onChange={(e) => setPassInput(e.target.value)}
            placeholder="GLIMMER-XXXX-XXXX-XXXX-XXXX"
          />
          <button type="submit" className="btn-ghost">
            開啟包廂鑰匙
          </button>
          <Link href="/app?plan=SINGLE_199" className="text-xs text-amber underline underline-offset-4">
            🥃 深夜通話加時微醺杯（NT$199）
          </Link>
        </form>
        {passNotice && <p className="mt-2 text-sm text-amber">{passNotice}</p>}
      </details>

      {/* Full-Screen 📞 語音通話 Overlay */}
      {callOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="深夜語音通話中"
          className="fixed inset-0 z-50 flex flex-col items-center justify-between bg-gradient-to-b from-[#110e15] via-[#0b0b0f] to-[#19110a] px-6 py-8 text-center"
        >
          <div className="flex w-full max-w-md items-center justify-between text-xs text-mist">
            <span className="inline-flex items-center gap-1.5 text-emerald-300">
              <span className="size-2 animate-pulse rounded-full bg-emerald-400" />
              深夜語音通話中
            </span>
            <span className="font-mono text-sm text-amber">{formatTimer(callSeconds)}</span>
            <button
              type="button"
              onClick={() => setCallCaptionsOn((v) => !v)}
              className="rounded-full border border-whisky/30 px-3 py-1 text-xs text-cream hover:border-amber"
            >
              {callCaptionsOn ? "字幕：開" : "字幕：關"}
            </button>
          </div>

          {callTextOnly && (
            <p className="mt-3 w-full max-w-md rounded-xl border border-amber/30 bg-amber/10 px-4 py-2 text-xs leading-relaxed text-amber">
              若想直接開口講電話，可點右上角「⋯」改以 Safari／Chrome 開啟包廂
            </p>
          )}

          {callTapToPlayUrl && (
            <button
              type="button"
              onClick={() => {
                const el = callAudioRef.current;
                if (!el) return;
                el.src = callTapToPlayUrl;
                void el.play().then(() => setCallTapToPlayUrl(""), () => {});
              }}
              className="btn-primary mt-3 px-5 py-2 text-sm"
            >
              ▶ 點一下播放{roleMeta.pronoun}的語音回話
            </button>
          )}

          {/* Breathing Character Avatar */}
          <div className="flex flex-col items-center">
            <button type="button" onClick={handleBargeInAndListen} title="點一下立即插話" className="relative flex size-36 items-center justify-center focus:outline-none">
              <div className="call-pulse absolute inset-0 rounded-full bg-amber/25 blur-xl" />
              <div className="call-pulse absolute inset-2 rounded-full border border-amber/40" />
              <div className="relative flex size-28 items-center justify-center rounded-full border-2 border-amber/70 bg-ink text-5xl shadow-[0_0_40px_rgba(224,159,62,0.35)]">
                {roleMeta.avatar}
              </div>
            </button>
            <h2 className="mt-5 font-display text-2xl font-semibold text-cream">{roleMeta.name}</h2>
            <p className="mt-1 text-xs text-amber">
              🔥 微醺默契度 {baseWarmth}° ·{" "}
              {callListening
                ? "聽你說…"
                : callSpeaking
                  ? "正在開口…（點頭像可插話）"
                  : callBusy
                    ? "聽到了，馬上回你…"
                    : callWsReady
                      ? "全雙工電話連線中"
                      : "電話連線中"}
            </p>
            {callListening && callInterimText && (
              <div className="mt-2 flex items-center gap-2 rounded-full border border-amber/40 bg-amber/10 px-3.5 py-1 text-xs text-cream">
                <span className="max-w-[200px] truncate">「{callInterimText}」</span>
                <button
                  type="button"
                  onClick={flushListeningNow}
                  className="shrink-0 rounded-full bg-amber px-2.5 py-0.5 font-semibold text-ink"
                >
                  ⚡ 立即送出
                </button>
              </div>
            )}
            {(callSpeaking || callBusy) && !callListening && (
              <button
                type="button"
                onClick={handleBargeInAndListen}
                className="mt-2 rounded-full border border-amber/50 bg-black/50 px-3.5 py-1 text-xs text-amber hover:bg-amber/15"
              >
                ✋ 插話打斷
              </button>
            )}

            {/* Live Waveform */}
            <div className="mt-5 flex h-9 w-56 items-center justify-between gap-1.5" aria-hidden="true">
              {WAVE_BARS.slice(0, 14).map((h, i) => (
                <span
                  key={i}
                  className="wave-bar w-1.5 rounded-full bg-gradient-to-t from-whisky to-amber"
                  style={{ height: `${h}%`, animationDelay: `${(i % 5) * 0.14}s` }}
                />
              ))}
            </div>

            {callCaptionsOn && callCaption && (
              <p className="mt-5 max-w-md rounded-2xl border border-whisky/20 bg-black/40 px-5 py-3 text-sm leading-relaxed text-cream/95">
                「{callCaption}」
              </p>
            )}

            {callPaywallMsg && (
              <div className="mt-4 max-w-md space-y-2 rounded-2xl border border-amber/45 bg-amber/10 p-4 text-left text-xs text-cream">
                <p>{callPaywallMsg}</p>
                <div className="flex flex-wrap gap-2 pt-1">
                  <Link href="/app?plan=PASS_599" className="btn-primary px-4 py-2 text-xs">
                    🗝️ 收下 7 日專屬包廂鑰匙（NT$599）
                  </Link>
                  <Link href="/app?plan=SINGLE_199" className="btn-ghost px-4 py-2 text-xs">
                    🥃 深夜通話加時微醺杯（NT$199）
                  </Link>
                </div>
              </div>
            )}
          </div>

          {/* Call Controls: Mic + Fallback Text + Hang Up */}
          <div className="w-full max-w-md space-y-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void sendVoiceCallTurn(callInput);
              }}
              className="flex items-center gap-2"
            >
              <input
                className="field flex-1 text-sm"
                value={callInput}
                onChange={(e) => setCallInput(e.target.value)}
                placeholder={callTextOnly ? "在這裡打字說話，" + roleMeta.pronoun + "會親口用語音回你…" : "不方便開口？直接打字，我一樣用語音回你…"}
                disabled={callBusy}
              />
              <button
                type="submit"
                disabled={callBusy || !callInput.trim()}
                className={(callTextOnly ? "btn-primary" : "btn-ghost") + " shrink-0 px-4 py-2 text-xs"}
              >
                {callTextOnly ? "送出・聽語音回話" : "傳送"}
              </button>
            </form>

            {callTextOnly ? (
              <p className="text-sm font-semibold text-amber">⌨️ 打字說話・聽他／她親口語音回話</p>
            ) : null}
            <div className="flex items-center justify-center gap-6">
              {!callTextOnly && (
              <button
                type="button"
                onClick={toggleVoiceMic}
                className={
                  "flex size-16 flex-col items-center justify-center rounded-full border text-xs font-semibold transition " +
                  (callListening
                    ? "border-amber bg-amber text-ink shadow-[0_0_28px_rgba(224,159,62,0.65)]"
                    : "border-whisky/40 bg-white/10 text-cream hover:border-amber")
                }
              >
                <span className="text-xl">{callListening ? "🎙️" : "🎤"}</span>
                <span>{callListening ? "送出" : callSpeaking ? "插話" : "說話"}</span>
              </button>

              )}
              <button
                type="button"
                onClick={() => setCallOpen(false)}
                className="flex size-16 flex-col items-center justify-center rounded-full bg-rose-600 text-xs font-semibold text-white shadow-[0_0_24px_rgba(225,29,72,0.5)] transition hover:bg-rose-500"
              >
                <span className="text-xl">📵</span>
                <span>掛斷</span>
              </button>
            </div>

            {callTurns >= 2 && !passCode && (
              <p className="text-xs text-amber/90">
                想繼續這通深夜電話？
                <Link href="/app?plan=SINGLE_199" className="ml-1 underline">
                  🥃 加點深夜通話微醺杯（NT$199）
                </Link>
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
