import type {
  Address, ChatResponse, Contact, Dashboard, EvaluationCaseInput, EvaluationDatasetType,
  EvaluationResult, Health, Order, Preferences, Reminder, UsabilityRecord, UsabilityResult,
} from "./types";

export type CompanionRole = "friend" | "storyteller" | "daily";
export type CompanionTopic = "pingshu" | "opera" | "gardening" | "walking";
export type CompanionTurn = { role: "user" | "assistant"; content: string };
export type CompanionReply = {
  reply: string;
  source: "local" | "model";
  suggestions: string[];
  preference_offer: CompanionTopic | null;
  story_step: number;
  handoff: boolean;
};

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) || "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    } catch {
      /* ignore */
    }
    if (res.status === 405 && path === "/api/usability/analyze") {
      detail = "当前运行的后端版本不支持用户测试汇总。请停止服务后重新运行 run.sh（Windows 使用 run.ps1），再刷新页面。";
    }
    throw new Error(detail || `请求失败（${res.status}）`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  companion: (body: {
    role: CompanionRole; text: string; history: CompanionTurn[]; topic: CompanionTopic | null;
    story_step: number; cloud: boolean;
  }, signal: AbortSignal) => request<CompanionReply>("/api/companion/chat", {
    method: "POST", body: JSON.stringify(body), signal,
  }),
  health: () => request<Health>("/api/health"),
  newSession: () => request<ChatResponse>("/api/session", { method: "POST" }),
  chat: (session_id: string, text: string, device?: Record<string, unknown>) =>
    request<ChatResponse>("/api/chat", {
      method: "POST",
      body: JSON.stringify({ session_id, text, device }),
    }),
  action: (session_id: string, action: "confirm" | "cancel") =>
    request<ChatResponse>("/api/action", {
      method: "POST",
      body: JSON.stringify({ session_id, action }),
    }),
  orders: () => request<Order[]>("/api/orders"),
  order: (id: string) => request<Order>(`/api/orders/${id}`),
  advanceOrder: (id: string) => request<Order>(`/api/orders/${id}/advance`, { method: "POST" }),
  cancelOrder: (id: string) => request<Order>(`/api/orders/${id}/cancel`, { method: "POST" }),
  reminders: () => request<Reminder[]>("/api/reminders"),
  addReminder: (title: string, due_at: string) =>
    request<Reminder>("/api/reminders", {
      method: "POST",
      body: JSON.stringify({ title, due_at }),
    }),
  deleteReminder: (id: string) =>
    request<{ ok: boolean }>(`/api/reminders/${id}`, { method: "DELETE" }),
  contacts: () => request<Contact[]>("/api/contacts"),
  addContact: (body: { name: string; phone: string; alias?: string[]; relation?: string }) =>
    request<Contact>("/api/contacts", { method: "POST", body: JSON.stringify(body) }),
  deleteContact: (id: string) =>
    request<{ ok: boolean }>(`/api/contacts/${id}`, { method: "DELETE" }),
  addresses: () => request<Address[]>("/api/addresses"),
  addAddress: (body: {
    label: string; detail: string; contact_name?: string; phone?: string; is_default?: boolean;
  }) => request<Address>("/api/addresses", { method: "POST", body: JSON.stringify(body) }),
  deleteAddress: (id: string) =>
    request<{ ok: boolean }>(`/api/addresses/${id}`, { method: "DELETE" }),
  preferences: () => request<Preferences>("/api/preferences"),
  savePreferences: (values: Record<string, string>) =>
    request<Preferences>("/api/preferences", {
      method: "PATCH",
      body: JSON.stringify({ values }),
    }),
  dashboard: () => request<Dashboard>("/api/dashboard"),
  evaluationSeed: () => request<{
    name: string; dataset_type: EvaluationDatasetType; cases: EvaluationCaseInput[];
  }>("/api/evaluation/seed"),
  runEvaluation: (body: {
    name: string; dataset_type: EvaluationDatasetType; cases: EvaluationCaseInput[];
  }) => request<EvaluationResult>("/api/evaluation/run", {
    method: "POST",
    body: JSON.stringify(body),
  }),
  analyzeUsability: (body: { name: string; records: UsabilityRecord[] }) =>
    request<UsabilityResult>("/api/usability/analyze", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  resetDemo: () => request<{ ok: boolean; message: string }>("/api/demo/reset", { method: "POST" }),
};
