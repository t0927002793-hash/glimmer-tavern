export type PlanCode = "SINGLE_199" | "PASS_599";

export type Reply = { style: string; message: string; reason: string; timing: string };

export type ReplyPreview = { style: string; prefix: string; masked_tail: string };

export type Report = {
  overview: string;
  subtext_cards: { quote: string; surface: string; subtext: string }[];
  true_concerns: string[];
  signal: "GREEN" | "YELLOW" | "RED";
  signal_reason: string;
  replies: Reply[];
  voice_script: string;
  compatibility_insight?: string | null;
};

export type Order = {
  order_no: string;
  status: "PENDING" | "PENDING_MANUAL" | "PAID";
  plan_code: PlanCode | null;
  amount: number | null;
  preview: {
    relationship_temperature: number;
    emotion_tags: string[];
    diagnosis: string;
    power_dynamic?: string;
    fatal_minefield?: string;
    reply_previews?: ReplyPreview[];
    hidden_clue_count?: number;
    teaser_hook?: string;
    has_compatibility_bonus?: boolean;
    safety_notice: string | null;
  };
  locked_sections: string[];
  receipt?: { status: string; message: string | null };
  report?: Report;
  pass?: { code: string; expires_at: string; daily_limit: number };
};

export type Checkout = {
  order_no: string;
  plan_code: PlanCode;
  plan_name: string;
  amount: number;
  twqr: { bank_name: string; account_last5: string | null; account_name?: string | null; image_url: string | null } | null;
  newebpay: boolean;
  mode?: "TWQR_AI" | "NEWEBPAY" | "BOTH";
  newebpay_ready?: boolean;
  status_message?: string;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly payload?: unknown,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("X-Access-Token", token);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch("/api/v1" + path, { credentials: "include", ...init, headers });
  } catch {
    throw new ApiError("網路連線不穩，請確認後再試一次", 0);
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : typeof detail?.message === "string"
          ? detail.message
          : "服務暫時無法使用，請稍後再試";
    throw new ApiError(msg, response.status, detail);
  }
  return body as T;
}

export const errorText = (error: unknown) =>
  error instanceof ApiError ? error.message : "發生未預期的狀況，請稍後再試";
