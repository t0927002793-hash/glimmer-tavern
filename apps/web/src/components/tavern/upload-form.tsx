"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState, type FormEvent, type RefObject } from "react";
import { api, errorText, type Order } from "@/lib/api";
import { compressImage } from "@/lib/compress-image";
import { readPersona } from "@/lib/persona";
import { DualVoiceButtons } from "@/components/dual-voice-buttons";
import { PersonaPicker } from "@/components/persona-picker";

const MAX_FILES = 3;
const MAX_BYTES = 5 * 1024 * 1024;
export const IMAGE_ACCEPT = "image/png,image/jpeg,image/webp";
const relationships = ["曖昧中", "交往中", "分開後", "朋友", "同事", "家人"];
const progress = ["正在讀取對話截圖...", "正在拆解對方潛台詞與權力高低位...", "正在擬定 3 組避雷回訊..."];

type Picture = { file: File; url: string };
type Props = {
  lineToken: RefObject<string>;
  onAnalyzed: (token: string, order: Order) => void;
};

export function UploadForm({ lineToken, onAnalyzed }: Props) {
  const [pictures, setPictures] = useState<Picture[]>([]);
  const [relationship, setRelationship] = useState("");
  const [question, setQuestion] = useState("");
  const [userZodiac, setUserZodiac] = useState("");
  const [partnerZodiac, setPartnerZodiac] = useState("");
  const [passCode, setPassCode] = useState("");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(() => setStep((value) => (value + 1) % progress.length), 1500);
    return () => clearInterval(timer);
  }, [busy]);

  function addFiles(list: FileList | null) {
    const files = Array.from(list ?? []);
    if (!files.length) return;
    if (files.some((file) => !IMAGE_ACCEPT.split(",").includes(file.type))) {
      return setError("只接受 PNG、JPG 或 WEBP 圖片");
    }
    if (files.some((file) => file.size > MAX_BYTES)) return setError("單張圖片不可超過 5MB");
    if (pictures.length + files.length > MAX_FILES) return setError("一次最多上傳 3 張截圖");
    setError("");
    setPictures([...pictures, ...files.map((file) => ({ file, url: URL.createObjectURL(file) }))]);
  }

  function remove(target: Picture) {
    URL.revokeObjectURL(target.url);
    setPictures(pictures.filter((picture) => picture !== target));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!pictures.length) return setError("請先上傳至少一張聊天截圖");
    setError("");
    setStep(0);
    setBusy(true);
    const compressed = await Promise.all(pictures.map(({ file }) => compressImage(file)));
    const form = new FormData();
    compressed.forEach((file) => form.append("images", file, file.name));
    form.set("advisor_persona", readPersona());
    form.set("relationship", relationship);
    form.set("question", question);
    if (userZodiac.trim()) form.set("user_zodiac", userZodiac.trim());
    if (partnerZodiac.trim()) form.set("partner_zodiac", partnerZodiac.trim());
    form.set("pass_code", passCode);
    form.set("line_id_token", lineToken.current);
    try {
      const result = await api<{ access_token: string; order: Order }>("/analyze", { method: "POST", body: form });
      pictures.forEach(({ url }) => URL.revokeObjectURL(url));
      onAnalyzed(result.access_token, result.order);
    } catch (reason) {
      setError(errorText(reason));
      setBusy(false);
    }
  }

  if (busy) {
    return (
      <div className="glass rounded-3xl px-6 py-24 text-center" role="status">
        <div className="ember mx-auto size-20 animate-pulse rounded-full bg-amber/50 blur-xl" />
        <p key={step} className="mt-8 animate-pulse font-display text-2xl transition-opacity" aria-live="polite">
          {progress[step]}
        </p>
        <div className="mx-auto mt-6 flex w-48 gap-2" aria-hidden="true">
          {progress.map((label, index) => (
            <span
              key={label}
              className={"h-1.5 flex-1 rounded-full transition-colors " + (index <= step ? "bg-amber" : "bg-white/10")}
            />
          ))}
        </div>
        <p className="mt-4 text-mist">調酒師正在看你的對話，請先不要關閉頁面</p>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-8">
      <PersonaPicker />
      <div>
        <h1 className="font-display text-3xl font-semibold sm:text-4xl">把那段對話，放上吧檯</h1>
        <p className="mt-3 text-mist">先免費看初步診斷，再決定要不要解鎖完整報告。</p>
      </div>

      <div className="glass space-y-7 rounded-3xl p-5 sm:p-8">
        <div>
          <label
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              addFiles(event.dataTransfer.files);
            }}
            className={`flex min-h-44 flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-8 text-center transition-colors focus-within:border-amber ${
              dragging ? "border-amber bg-amber/10" : "border-whisky/30 bg-black/20 hover:border-whisky/60"
            }`}
          >
            <input
              type="file"
              multiple
              accept={IMAGE_ACCEPT}
              className="sr-only"
              onChange={(event) => {
                addFiles(event.target.files);
                event.target.value = "";
              }}
            />
            <span className="text-lg font-semibold text-amber">選擇聊天截圖</span>
            <span className="mt-1 text-sm text-mist">1 到 3 張，PNG、JPG、WEBP，單張 5MB 以內</span>
          </label>
          {pictures.length > 0 && (
            <ul className="mt-4 flex gap-3">
              {pictures.map((picture, index) => (
                <li key={picture.url} className="relative">
                  <Image
                    unoptimized
                    src={picture.url}
                    alt={`截圖 ${index + 1}`}
                    width={96}
                    height={128}
                    className="h-32 w-24 rounded-xl border border-whisky/25 object-cover"
                  />
                  <button
                    type="button"
                    onClick={() => remove(picture)}
                    aria-label={`移除截圖 ${index + 1}`}
                    className="absolute -top-2 -right-2 grid size-8 place-items-center rounded-full border border-whisky/40 bg-ink"
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-4">
            <DualVoiceButtons compact />
          </div>
        </div>

        <fieldset>
          <legend className="mb-3 font-semibold">
            你們的關係 <span className="text-sm font-normal text-mist">選填</span>
          </legend>
          <div className="flex flex-wrap gap-2">
            {relationships.map((item) => (
              <label
                key={item}
                className="rounded-full border border-whisky/25 px-4 py-2 text-sm has-checked:border-amber has-checked:bg-amber/15 has-checked:text-amber has-focus-visible:outline-2 has-focus-visible:outline-amber"
              >
                <input
                  type="checkbox"
                  className="sr-only"
                  checked={relationship === item}
                  onChange={() => setRelationship(relationship === item ? "" : item)}
                />
                {item}
              </label>
            ))}
          </div>
        </fieldset>

        <label className="block">
          <span className="mb-3 block font-semibold">
            最想知道的事 <span className="text-sm font-normal text-mist">選填</span>
          </span>
          <textarea
            className="field min-h-24"
            maxLength={300}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="例如：他說「再看看」，是在婉拒還是真的忙？"
          />
        </label>

        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="mb-2 block text-sm font-semibold">
              你的星座或生日 <span className="font-normal text-mist">選填・解鎖加贈契合度分析</span>
            </span>
            <input
              className="field"
              maxLength={40}
              value={userZodiac}
              onChange={(event) => setUserZodiac(event.target.value)}
              placeholder="例如：天蠍座 或 1995/11/02"
            />
          </label>
          <label className="block">
            <span className="mb-2 block text-sm font-semibold">
              對方的星座或生日 <span className="font-normal text-mist">選填</span>
            </span>
            <input
              className="field"
              maxLength={40}
              value={partnerZodiac}
              onChange={(event) => setPartnerZodiac(event.target.value)}
              placeholder="例如：水瓶座 或 02/10"
            />
          </label>
        </div>

        <label className="block">
          <span className="mb-3 block font-semibold">
            7 日通行證代碼 <span className="text-sm font-normal text-mist">已購買者填寫，直接解鎖完整報告</span>
          </span>
          <input
            className="field uppercase placeholder:normal-case"
            value={passCode}
            maxLength={40}
            autoComplete="off"
            onChange={(event) => setPassCode(event.target.value)}
            placeholder="GLIMMER-XXXX-XXXX-XXXX-XXXX"
          />
        </label>
      </div>

      {error && (
        <p role="alert" className="rounded-2xl border border-red-400/40 bg-red-500/10 px-5 py-3 text-red-200">
          {error}
        </p>
      )}
      <div>
        <button type="submit" disabled={busy} className="btn-primary w-full text-lg">
          {busy ? progress[step] : passCode.trim() ? "使用通行證分析" : "免費看初步診斷"}
        </button>
        <p className="mt-4 text-sm text-mist">
          送出即表示您有權使用這些截圖，並同意由第三方服務處理以產生分析。建議先遮蔽姓名與電話。詳見
          <Link href="/privacy" target="_blank" className="text-whisky underline underline-offset-4">
            隱私權政策
          </Link>
          。
        </p>
      </div>
    </form>
  );
}

