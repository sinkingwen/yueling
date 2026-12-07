/** 与后端 /api 响应保持一致的类型定义。 */

export type Risk = "auto" | "confirm" | "blocked";

export interface Option {
  label: string;
  value: string;
}

export interface Understanding {
  intent: string;
  label: string;
  confidence: number;
  slots: Record<string, unknown>;
  missing: string[];
  risk: Risk;
  risk_label: string;
  tool: string;
  reason: string;
  question: string;
  options: Option[];
  alternatives: Array<Record<string, unknown>>;
  trace: string[];
  engine: "rule" | "llm" | "dialogue" | string;
}

export interface Pending {
  intent: string;
  label: string;
  stage: "collect" | "confirm" | string;
  question: string;
  missing: string[];
}

export interface Card {
  kind: string;
  title?: string;
  [key: string]: unknown;
}

export interface ChatResponse {
  session_id: string;
  reply: string;
  speech: string;
  kind: string;
  cards: Card[];
  card: Card | null;
  understanding: Understanding | null;
  pending: Pending | null;
  suggestions: string[];
  options: Option[];
}

export interface Reminder {
  id: string;
  title: string;
  due_at: string;
  due_text: string;
  repeat_rule: string;
  status: string;
  source?: string;
  created_at: string;
}

export interface OrderItem {
  item_id?: string;
  name: string;
  price: number;
  qty: number;
  subtotal: number;
}

export interface Pricing {
  items_total: number;
  delivery_fee: number;
  packaging_fee: number;
  discount: number;
  total: number;
}

export interface Order {
  id: string;
  order_no: string;
  merchant_name: string;
  items: OrderItem[];
  pricing: Pricing;
  address: string;
  phone?: string;
  note?: string;
  status: string;
  status_label: string;
  progress: number;
  eta_minutes: number;
  eta_text: string;
  created_at: string;
  timeline: Array<{ status: string; label: string; detail: string; done: boolean; active: boolean }>;
}

export interface Contact {
  id: string;
  name: string;
  phone: string;
  alias: string[];
  relation: string;
  color: string;
  favorite: boolean;
}

export interface Address {
  id: string;
  label: string;
  detail: string;
  contact_name: string;
  phone: string;
  is_default: boolean;
}

export interface Preferences {
  [key: string]: string;
}

export interface Health {
  ok: boolean;
  app: string;
  version: string;
  time: string;
  llm: { configured: boolean; mode: string; model: string; active: boolean };
  web: boolean;
  stats: { contacts: number; addresses: number; reminders: number; orders: number };
  city: string;
}

export interface Dashboard {
  reminders: Reminder[];
  orders: Order[];
  contacts: Contact[];
  addresses: Address[];
  tasks: Array<Record<string, unknown>>;
  notes: Array<Record<string, unknown>>;
}

export type EvaluationDatasetType = "independent" | "development" | "seed";

export interface EvaluationCaseInput {
  id: string;
  group: string;
  text: string;
  expected_intent: string;
  expected_risk?: Risk;
  expected_missing?: string[];
  expected_slots?: Record<string, unknown>;
  slot_equals?: Record<string, unknown>;
  slot_text_contains?: Array<string | number | boolean>;
  base_time?: string;
  default_city?: string;
}

export interface EvaluationCaseResult {
  id: string;
  group: string;
  text: string;
  expected_intent: string;
  actual_intent: string;
  expected_risk: Risk | null;
  actual_risk: Risk;
  expected_missing: string[] | null;
  actual_missing: string[];
  expected_slots: Record<string, unknown>;
  actual_slot_values: Record<string, unknown>;
  actual_slots: Record<string, unknown>;
  checks: Record<string, boolean>;
  failed_checks: string[];
  passed: boolean;
  reason: string;
}

export interface EvaluationMetric {
  label: string;
  support: number;
  predicted: number;
  precision: number | null;
  recall: number | null;
  f1: number | null;
}

export interface EvaluationResult {
  schema_version: number;
  generated_at: string;
  dataset: {
    name: string;
    type: EvaluationDatasetType;
    cases: number;
    stored: boolean;
  };
  summary: {
    cases: number;
    intent_correct: number;
    intent_accuracy: number | null;
    macro_f1: number | null;
    fully_passed: number;
    case_pass_rate: number | null;
    annotated_slot_fields: number;
    slot_precision: number | null;
    slot_recall: number | null;
    slot_f1: number | null;
    groups: Record<string, { cases: number; intent_accuracy: number | null; case_pass_rate: number | null }>;
    per_intent: Record<string, EvaluationMetric>;
    confusions: Array<{ expected: string; actual: string; count: number }>;
  };
  warnings: string[];
  cases: EvaluationCaseResult[];
  report_markdown: string;
}

export type UsabilityOutcome = "independent" | "assisted" | "failed";
export type UsabilityModality = "voice" | "touch" | "mixed";

export interface UsabilityRecord {
  participant_id: string;
  age_band: "55-64" | "65-74" | "75+" | "未记录";
  modality: UsabilityModality;
  task_id: string;
  task_label: string;
  outcome: UsabilityOutcome;
  duration_seconds: number;
  error_count: number;
  prompt_count: number;
  voice_attempted: boolean;
  voice_first_try: boolean | null;
  parameter_check_required: boolean;
  parameter_repeated_correctly: boolean | null;
  unauthorized_external_action: boolean;
  ease_score: number | null;
  consent: boolean;
}

export interface UsabilityGroupMetric {
  attempts: number;
  independent: number;
  assisted: number;
  failed: number;
  independent_completion_rate: number | null;
  total_completion_rate: number | null;
  median_duration_seconds: number | null;
  mean_errors: number | null;
  mean_prompts: number | null;
}

export interface UsabilityResult {
  schema_version: number;
  generated_at: string;
  study: { name: string; stored: boolean; participants: number; records: number };
  summary: UsabilityGroupMetric & {
    participants: number;
    voice_attempts: number;
    voice_first_try_rate: number | null;
    parameter_checks: number;
    parameter_repeat_accuracy: number | null;
    unauthorized_external_actions: number;
    ease_responses: number;
    mean_ease_score: number | null;
  };
  tasks: Record<string, UsabilityGroupMetric & { label: string }>;
  modalities: Record<string, UsabilityGroupMetric & { participants: number }>;
  warnings: string[];
  report_markdown: string;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  text: string;
  cards: Card[];
  options: Option[];
  suggestions: string[];
  understanding: Understanding | null;
  pending: Pending | null;
  time: string;
  welcome?: boolean;
}
