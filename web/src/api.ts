import { Capacitor } from "@capacitor/core";

export type Role = "student" | "teacher" | "admin";
export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
}
export interface Session {
  access_token: string;
  user: User;
  expires_at: number;
}
export interface Page<T> {
  items: T[];
  next_cursor?: number | string | null;
}
export interface Course {
  id: number;
  name: string;
  description: string;
  status: string;
  revision: number;
}
export interface Video {
  id: number;
  title: string;
  status: string;
  youtube_id: string | null;
  source_kind: string;
  playback_youtube_id?: string | null;
  duration_ms: number | null;
  error: string | null;
}
export interface Citation {
  id: number;
  video_id: number;
  title: string;
  start_ms: number;
  end_ms: number;
  text: string;
}
export interface Message {
  id: number;
  question: string;
  answer: string | null;
  citations: Citation[];
  status: string;
  error?: string | null;
  attempt: number;
}
export interface Quiz {
  id: number;
  questions: { question: string; options: string[] }[];
}
export interface Grade {
  score: number;
  total: number;
  items: {
    correct: boolean;
    correct_index: number;
    explanation: string;
    citations: Citation[];
  }[];
}
export interface Short {
  id: number;
  title: string;
  course_id: number;
  course_name: string;
  published_at?: number;
  youtube_id: string | null;
}
export interface Script {
  id: number;
  topic: string;
  status: string;
  current_version: number;
}
export interface ScriptDetail extends Script {
  versions: {
    version: number;
    content: {
      title: string;
      hook: string;
      scenes: { narration: string; visual: string; cited_ids: number[] }[];
    };
    evidence: Citation[];
  }[];
}
export interface Asset {
  id: number;
  title: string;
  status: string;
  youtube_id: string | null;
  review_version: number;
  can_republish?: boolean;
  error: string | null;
  reason: string | null;
}
export interface RenderJob {
  id: number;
  topic: string;
  status: string;
  error: string | null;
  asset_id: number | null;
  render_mode?: string;
}
export interface Enrollment {
  id: number;
  name: string;
  email: string;
  active: number;
  account_active?: number;
}
export interface Notification {
  id: number;
  title: string;
  body: string;
  read_at: number | null;
  course_id?: number | null;
  kind?: string;
  target_id?: number | null;
}
export interface AdminUser extends User {
  active: number;
}

export const isNative = Capacitor.isNativePlatform();
const configured = import.meta.env.VITE_API_BASE || "";
export const initialBase = isNative
  ? localStorage.getItem("focusflow-api") || configured
  : "";

export function validateBase(value: string): string {
  const url = new URL(value.trim());
  if (
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  )
    throw new Error("請輸入完整 HTTPS 伺服器網址，例如 https://example.org");
  return url.origin;
}
const errors: Record<string, string> = {
  invalid_credentials: "帳號、密碼或角色有誤",
  demo_unavailable: "這個伺服器尚未開放 Demo 試用",
  login_locked: "登入失敗次數過多，請稍後重試",
  authentication_required: "請重新登入",
  session_invalid: "登入已過期",
  course_not_found: "課程不存在或沒有權限",
  daily_limit_reached: "今日提問額度已用完",
  question_quota_exceeded: "提問額度已用完",
  conversation_busy: "這個對話還在生成答案，請稍後再試",
  request_expired: "先前的回答已逾時，請重新回答",
  message_not_retryable: "目前無法重新回答，請重新整理對話",
  course_content_changed: "課程教材已更新，請重新提問",
  course_changed: "課程內容已更新，請重新整理",
  script_not_approved: "請先核准腳本",
  video_tts_failed: "語音服務暫時無法使用",
  video_script_too_long: "腳本過長，請縮短後重新審核",
  render_queue_full: "生成佇列已滿",
  provider_timeout: "AI 服務逾時",
  classroom_quota_exceeded: "今日互動課堂生成額度已用完",
  classroom_generation_failed: "課堂生成格式不完整，請重新嘗試",
  reverse_generation_failed: "AI 追問或評量格式不完整，請重試",
  reverse_session_changed: "教學進度已變更，請重新開始",
  reverse_session_not_found: "教學紀錄不存在",
  reverse_answer_required: "請先用自己的話回答學生",
  voice_busy: "語音服務忙碌中，請重試",
  voice_quota_exceeded: "語音服務使用量已達上限，請稍後重試",
  study_generation_failed: "教材生成或來源查核未通過，請重新嘗試",
  no_study_evidence: "目前沒有足夠的教材依據",
  lab_busy: "AI 教材設計室忙碌中，請稍後再試",
  sql_lab_fixed_topics: "請使用課程內的 SQL 專用實驗",
  lab_topic_outside_course: "請選擇本課程的教材主題",
  lab_quota_exceeded: "今日互動教材生成額度已用完",
  lab_generation_failed: "互動教材生成失敗，請重新嘗試",
  llm_not_configured: "尚未設定 AI 模型",
  provider_unavailable: "AI 服務暫時無法連線",
  no_script_evidence: "目前沒有足夠教材證據",
  line_not_configured: "LINE 助教尚未設定服務憑證",
  demo_line_binding_disabled: "請使用自己的學生帳號綁定 LINE",
  mail_not_configured: "尚未設定郵件服務",
  youtube_not_configured: "尚未設定 YouTube 授權",
  invalid_or_expired_reset: "驗證碼無效或已到期",
  invalid_invitation: "邀請碼無效或已到期",
  offline_not_allowed: "此教材未開放離線下載",
  invalid_current_password: "目前密碼錯誤",
  current_password_required: "請輸入目前密碼",
};
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
  ) {
    super(errors[code] || `操作失敗（${status}：${code}）`);
  }
}
async function check(response: Response) {
  if (response.ok) return response;
  const data = await response.json().catch(() => null);
  throw new ApiError(response.status, data?.detail?.code || "request_failed");
}
export class Api {
  constructor(
    readonly base: string,
    readonly credential?: string,
    private expired?: () => void,
  ) {}
  private async fetch(path: string, options: RequestInit = {}) {
    if (!path.startsWith("/") || path.startsWith("//"))
      throw new Error("Invalid API path");
    const headers = new Headers(options.headers);
    if (this.credential)
      headers.set("Authorization", "Bearer " + this.credential);
    try {
      return await check(
        await fetch(this.base + path, {
          ...options,
          headers,
          credentials: "omit",
          redirect: "error",
          cache: "no-store",
        }),
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 401 && this.credential)
        this.expired?.();
      throw error;
    }
  }
  async json<T = unknown>(
    path: string,
    method = "GET",
    body?: unknown,
    signal?: AbortSignal,
  ): Promise<T> {
    const response = await this.fetch(path, {
      method,
      signal,
      ...(body === undefined
        ? {}
        : {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }),
    });
    return (response.status === 204 ? undefined : await response.json()) as T;
  }
  async list<T>(
    path: string,
    cursor?: string | number,
    parameter = "after",
    signal?: AbortSignal,
  ) {
    const url =
      cursor == null
        ? path
        : path +
          (path.includes("?") ? "&" : "?") +
          parameter +
          "=" +
          encodeURIComponent(cursor);
    return this.json<Page<T>>(url, "GET", undefined, signal);
  }
  async form<T = unknown>(
    path: string,
    method: string,
    body: FormData,
  ): Promise<T> {
    const response = await this.fetch(path, { method, body });
    return (response.status === 204 ? undefined : await response.json()) as T;
  }
  async speech(line: { text: string; speaker: "teacher" | "student" }, signal?: AbortSignal): Promise<Blob> {
    return (await this.fetch("/classroom/speech", {
      method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(line),
    })).blob();
  }
  async blob(path: string, signal?: AbortSignal): Promise<Blob> {
    return (await this.fetch(path, { signal })).blob();
  }
  async range(
    path: string,
    start: number,
    end: number,
    signal?: AbortSignal,
  ): Promise<ArrayBuffer> {
    const response = await this.fetch(path, {
      signal,
      headers: { Range: "bytes=" + start + "-" + end },
    });
    const data = await response.arrayBuffer();
    if (response.status !== 206 || data.byteLength !== end - start + 1)
      throw new Error("教材下載資料不完整");
    return data;
  }
  async media(path: string, signal?: AbortSignal) {
    const grant = await this.json<{ url: string; expires_at: number }>(
      "/web-media",
      "POST",
      { path },
      signal,
    );
    return { ...grant, url: this.base + grant.url };
  }
  async upload(root: string, file: File, onProgress: (n: number) => void) {
    if (!file.size || file.size > 524288000)
      throw new Error("影片大小須在 500 MiB 以內");
    const { id, chunk_size } = await this.json<{
      id: string;
      chunk_size: number;
    }>(root + "/uploads", "POST", { filename: file.name, size: file.size });
    if (chunk_size < 1 || chunk_size > 8388608) throw new Error("上傳設定錯誤");
    let offset = 0;
    while (offset < file.size) {
      const chunk = file.slice(offset, offset + chunk_size);
      const response = await this.fetch(
        root + "/uploads/" + id + "/chunks?offset=" + offset,
        {
          method: "PUT",
          body: chunk,
          headers: { "Content-Type": "application/octet-stream" },
        },
      );
      const { received } = await response.json();
      if (received !== offset + chunk.size) throw new Error("上傳資料長度不符");
      offset = received;
      onProgress(Math.round((offset / file.size) * 100));
    }
    return id;
  }
  async ask(
    path: string,
    question: string,
    requestId: string,
    onPreview: (s: string) => void,
    signal: AbortSignal,
  ) {
    const response = await this.fetch(path + "/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/x-ndjson",
      },
      body: JSON.stringify({ question, request_id: requestId }),
      signal,
    });
    if (!response.body) throw new Error("無法讀取 AI 回應");
    const reader = response.body
      .pipeThrough(new TextDecoderStream())
      .getReader();
    let buffer = "";
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value;
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        if (buffer.length > 262144) throw new Error("AI 回應過長");
        for (const line of lines) {
          if (!line) continue;
          const event = JSON.parse(line);
          if (event.type === "preview") onPreview(event.answer);
          else if (event.type === "final") return event.message as Message;
          else if (event.type === "error")
            throw new ApiError(event.status, event.code);
        }
      }
      throw new Error("連線中斷，請重新整理對話");
    } finally {
      await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
  }
}
export const errorLabel = (code: string) => errors[code] || code;
export function errorText(error: unknown) {
  return error instanceof Error ? error.message : "操作失敗";
}
export const labels: Record<string, string> = {
  student: "學生",
  teacher: "教師",
  admin: "管理員",
  published: "已發布",
  draft: "草稿",
  archived: "已封存",
  completed: "已完成",
  queued: "等待處理",
  processing: "處理中",
  failed: "失敗",
  approved: "已核准",
  uploaded: "待審核",
  pending: "等待生成",
  running:"生成中",
  cancelled:"已取消",
  stale: "教材已更新，請重新提問",
  rendering: "生成中",
  rejected: "已退回",
  abandoned: "已放棄",
};
export const label = (value: string) => labels[value] || value;
export const stamp = (ms: number) =>
  `${Math.floor(ms / 60000)
    .toString()
    .padStart(2, "0")}:${Math.floor((ms / 1000) % 60)
    .toString()
    .padStart(2, "0")}`;
