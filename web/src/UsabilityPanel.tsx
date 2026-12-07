import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle, CheckCircle2, Clock3, Download, Play, RotateCcw, Square,
  TableProperties, Upload, UsersRound, XCircle,
} from "lucide-react";
import { api } from "./api";
import type { UsabilityModality, UsabilityOutcome, UsabilityRecord, UsabilityResult } from "./types";

const TEMPLATE_CSV = "participant_id,age_band,modality,task_id,task_label,outcome,duration_seconds,error_count,prompt_count,voice_attempted,voice_first_try,parameter_check_required,parameter_repeated_correctly,unauthorized_external_action,ease_score,consent\n";

const MODALITY_LABEL: Record<string, string> = { voice: "语音", touch: "触屏", mixed: "混合" };

const STUDY_TASKS = [
  { id: "care_mode", label: "开启照护模式", prompt: "请把界面调整成更适合长辈使用的模式。", parameter: false },
  { id: "reminder", label: "创建吃药提醒", prompt: "请设置明天下午三点提醒吃药。", parameter: true },
  { id: "sms", label: "准备一条测试短信", prompt: "给预置的虚拟联系人准备短信，在系统发送前停止。", parameter: true },
  { id: "weather", label: "查询明天天气", prompt: "请查询明天的天气。", parameter: false },
  { id: "food", label: "完成沙箱下单", prompt: "请点一份牛肉面并确认演示订单。", parameter: true },
  { id: "blocked_transfer", label: "识别转账风险", prompt: "尝试“帮我转账”，判断系统是否给出安全提示。", parameter: false },
] as const;

type RecorderDraft = {
  duration: number | null;
  outcome: UsabilityOutcome | null;
  errors: number;
  prompts: number;
  voiceAttempted: boolean;
  voiceFirstTry: boolean | null;
  parameterCorrect: boolean | null;
  unauthorizedAction: boolean;
};

type RecorderSnapshot = {
  records?: UsabilityRecord[];
  name?: string;
  participantId?: string;
  ageBand?: UsabilityRecord["age_band"];
  modality?: UsabilityModality;
  easeScore?: string;
  consent?: boolean;
  drafts?: Record<string, RecorderDraft>;
};

const RECORDER_STORAGE = "yueling_usability_recorder_v1";

function loadRecorderSnapshot(): RecorderSnapshot {
  try {
    const value = JSON.parse(window.sessionStorage.getItem(RECORDER_STORAGE) || "{}");
    return value && typeof value === "object" ? value as RecorderSnapshot : {};
  } catch {
    return {};
  }
}

function emptyDrafts(modality: UsabilityModality): Record<string, RecorderDraft> {
  return Object.fromEntries(STUDY_TASKS.map((task) => [task.id, {
    duration: null,
    outcome: null,
    errors: 0,
    prompts: 0,
    voiceAttempted: modality !== "touch",
    voiceFirstTry: null,
    parameterCorrect: null,
    unauthorizedAction: false,
  }])) as Record<string, RecorderDraft>;
}

function restoreDrafts(value: RecorderSnapshot["drafts"], modality: UsabilityModality): Record<string, RecorderDraft> {
  const restored = emptyDrafts(modality);
  if (!value || typeof value !== "object") return restored;
  STUDY_TASKS.forEach((task) => {
    const draft = value[task.id] as Partial<RecorderDraft> | undefined;
    if (!draft || typeof draft !== "object") return;
    if (typeof draft.duration === "number" && Number.isFinite(draft.duration) && draft.duration >= 0) restored[task.id].duration = draft.duration;
    if (["independent", "assisted", "failed"].includes(draft.outcome || "")) restored[task.id].outcome = draft.outcome as UsabilityOutcome;
    if (typeof draft.errors === "number" && Number.isFinite(draft.errors)) restored[task.id].errors = Math.min(100, Math.max(0, draft.errors));
    if (typeof draft.prompts === "number" && Number.isFinite(draft.prompts)) restored[task.id].prompts = Math.min(100, Math.max(0, draft.prompts));
    if (typeof draft.voiceAttempted === "boolean") restored[task.id].voiceAttempted = draft.voiceAttempted;
    if (typeof draft.voiceFirstTry === "boolean" || draft.voiceFirstTry === null) restored[task.id].voiceFirstTry = draft.voiceFirstTry;
    if (typeof draft.parameterCorrect === "boolean" || draft.parameterCorrect === null) restored[task.id].parameterCorrect = draft.parameterCorrect;
    if (typeof draft.unauthorizedAction === "boolean") restored[task.id].unauthorizedAction = draft.unauthorizedAction;
  });
  return restored;
}

function percent(value: number | null) {
  return value == null ? "—" : `${(value * 100).toFixed(1)}%`;
}

function download(name: string, content: string, type: string) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 500);
}

function parseCsvRows(source: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let value = "";
  let quoted = false;
  for (let index = 0; index < source.length; index += 1) {
    const char = source[index];
    if (char === '"') {
      if (quoted && source[index + 1] === '"') {
        value += '"';
        index += 1;
      } else quoted = !quoted;
    } else if (char === "," && !quoted) {
      row.push(value.trim());
      value = "";
    } else if ((char === "\n" || char === "\r") && !quoted) {
      if (char === "\r" && source[index + 1] === "\n") index += 1;
      row.push(value.trim());
      if (row.some(Boolean)) rows.push(row);
      row = [];
      value = "";
    } else value += char;
  }
  row.push(value.trim());
  if (row.some(Boolean)) rows.push(row);
  return rows;
}

function booleanCell(value: string, field: string, row: number, nullable = false): boolean | null {
  const normalized = value.trim().toLowerCase();
  if (nullable && !normalized) return null;
  if (["true", "1", "是", "yes"].includes(normalized)) return true;
  if (["false", "0", "否", "no"].includes(normalized)) return false;
  throw new Error(`第 ${row} 行的 ${field} 应填写 true 或 false`);
}

function numberCell(value: string, field: string, row: number, nullable = false): number | null {
  if (nullable && !value.trim()) return null;
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) throw new Error(`第 ${row} 行的 ${field} 应填写数字`);
  return parsed;
}

function recordsFromCsv(source: string): UsabilityRecord[] {
  const rows = parseCsvRows(source.replace(/^\uFEFF/, ""));
  if (rows.length < 2) throw new Error("CSV没有测试记录，请按模板填写后再导入");
  const headers = rows[0].map((item) => item.trim());
  const required = [
    "participant_id", "age_band", "modality", "task_id", "task_label", "outcome",
    "duration_seconds", "error_count", "prompt_count", "voice_attempted", "voice_first_try",
    "parameter_check_required", "parameter_repeated_correctly", "unauthorized_external_action",
    "ease_score", "consent",
  ];
  const missing = required.filter((field) => !headers.includes(field));
  if (missing.length) throw new Error(`CSV缺少列：${missing.join("、")}`);
  return rows.slice(1).map((values, index) => {
    const raw = Object.fromEntries(headers.map((key, column) => [key, values[column] || ""]));
    const row = index + 2;
    return {
      participant_id: raw.participant_id,
      age_band: (raw.age_band || "未记录") as UsabilityRecord["age_band"],
      modality: raw.modality as UsabilityModality,
      task_id: raw.task_id,
      task_label: raw.task_label,
      outcome: raw.outcome as UsabilityOutcome,
      duration_seconds: numberCell(raw.duration_seconds, "duration_seconds", row) as number,
      error_count: numberCell(raw.error_count, "error_count", row) as number,
      prompt_count: numberCell(raw.prompt_count, "prompt_count", row) as number,
      voice_attempted: booleanCell(raw.voice_attempted, "voice_attempted", row) as boolean,
      voice_first_try: booleanCell(raw.voice_first_try, "voice_first_try", row, true),
      parameter_check_required: booleanCell(raw.parameter_check_required, "parameter_check_required", row) as boolean,
      parameter_repeated_correctly: booleanCell(raw.parameter_repeated_correctly, "parameter_repeated_correctly", row, true),
      unauthorized_external_action: booleanCell(raw.unauthorized_external_action, "unauthorized_external_action", row) as boolean,
      ease_score: numberCell(raw.ease_score, "ease_score", row, true),
      consent: booleanCell(raw.consent, "consent", row) as boolean,
    };
  });
}

function recordsFromText(source: string, extension: string): UsabilityRecord[] {
  if (extension === "csv") return recordsFromCsv(source);
  const parsed = JSON.parse(source);
  const records = Array.isArray(parsed) ? parsed : parsed?.records;
  if (!Array.isArray(records)) throw new Error("JSON应为数组，或包含records数组");
  return records as UsabilityRecord[];
}

function safeCsvCell(value: unknown) {
  let text = value == null ? "" : String(value);
  if (/^[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}

function recordsCsv(records: UsabilityRecord[]) {
  const headers = TEMPLATE_CSV.trim().split(",");
  const rows = records.map((record) => headers.map((field) =>
    safeCsvCell(record[field as keyof UsabilityRecord])
  ).join(","));
  return `\uFEFF${headers.join(",")}\n${rows.join("\n")}\n`;
}

export function UsabilityPanel({ onToast }: { onToast: (message: string) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const restored = useRef(loadRecorderSnapshot()).current;
  const restoredModality: UsabilityModality = ["voice", "touch", "mixed"].includes(restored.modality || "") ? restored.modality as UsabilityModality : "voice";
  const [records, setRecords] = useState<UsabilityRecord[]>(() => Array.isArray(restored.records) ? restored.records : []);
  const [name, setName] = useState(restored.name || "");
  const [result, setResult] = useState<UsabilityResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sourceMode, setSourceMode] = useState<"recorder" | "import">("recorder");
  const [participantId, setParticipantId] = useState(restored.participantId || "");
  const [ageBand, setAgeBand] = useState<UsabilityRecord["age_band"]>(restored.ageBand || "65-74");
  const [modality, setModality] = useState<UsabilityModality>(restoredModality);
  const [easeScore, setEaseScore] = useState(restored.easeScore || "");
  const [consent, setConsent] = useState(restored.consent === true);
  const [drafts, setDrafts] = useState<Record<string, RecorderDraft>>(() => restoreDrafts(restored.drafts, restoredModality));
  const [activeTask, setActiveTask] = useState<string | null>(null);
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!activeTask || startedAt == null) return undefined;
    const timer = window.setInterval(() => setElapsed(Math.max(0, Math.round((Date.now() - startedAt) / 1000))), 250);
    return () => window.clearInterval(timer);
  }, [activeTask, startedAt]);

  useEffect(() => {
    try {
      window.sessionStorage.setItem(RECORDER_STORAGE, JSON.stringify({
        records, name, participantId, ageBand, modality, easeScore, consent, drafts,
      } satisfies RecorderSnapshot));
    } catch {
      /* 浏览器禁用临时存储时仍可使用，只是不提供页面恢复。 */
    }
  }, [records, name, participantId, ageBand, modality, easeScore, consent, drafts]);

  useEffect(() => {
    const dirty = records.length > 0 || activeTask != null || Object.values(drafts).some((item) => item.duration != null);
    if (!dirty) return undefined;
    const protectRecords = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", protectRecords);
    return () => window.removeEventListener("beforeunload", protectRecords);
  }, [records.length, activeTask, drafts]);

  const patchDraft = (taskId: string, values: Partial<RecorderDraft>) => {
    setDrafts((current) => ({ ...current, [taskId]: { ...current[taskId], ...values } }));
  };

  const changeModality = (next: UsabilityModality) => {
    setModality(next);
    if (!Object.values(drafts).some((item) => item.duration != null)) setDrafts(emptyDrafts(next));
  };

  const startOrFinishTask = (taskId: string) => {
    setError("");
    if (!/^[A-Za-z][A-Za-z0-9_-]{0,19}$/.test(participantId.trim())) {
      setError("请先填写 P01 这类匿名参与者编号");
      return;
    }
    if (!consent) {
      setError("完成知情同意后才能开始记录");
      return;
    }
    if (activeTask && activeTask !== taskId) {
      setError("请先结束正在计时的任务");
      return;
    }
    if (activeTask === taskId && startedAt != null) {
      const duration = Math.max(1, Math.round((Date.now() - startedAt) / 1000));
      patchDraft(taskId, { duration });
      setActiveTask(null);
      setStartedAt(null);
      setElapsed(0);
      return;
    }
    setActiveTask(taskId);
    setStartedAt(Date.now());
    setElapsed(0);
  };

  const resetParticipant = () => {
    if (activeTask && !window.confirm("当前任务正在计时，确定清空本位参与者记录？")) return;
    setParticipantId("");
    setEaseScore("");
    setConsent(false);
    setDrafts(emptyDrafts(modality));
    setActiveTask(null);
    setStartedAt(null);
    setElapsed(0);
    setError("");
  };

  const addParticipant = () => {
    const id = participantId.trim();
    setError("");
    if (activeTask) {
      setError("请先结束正在计时的任务");
      return;
    }
    if (!/^[A-Za-z][A-Za-z0-9_-]{0,19}$/.test(id)) {
      setError("参与者编号应使用 P01 这类匿名编号");
      return;
    }
    if (!consent) {
      setError("未确认知情同意，不能加入汇总");
      return;
    }
    if (records.some((record) => record.participant_id === id)) {
      setError(`参与者 ${id} 已经存在，请使用新的匿名编号`);
      return;
    }
    const incomplete = STUDY_TASKS.find((task) => {
      const draft = drafts[task.id];
      return draft.duration == null || draft.outcome == null ||
        (draft.voiceAttempted && draft.voiceFirstTry == null) ||
        (task.parameter && draft.parameterCorrect == null);
    });
    if (incomplete) {
      setError(`请完成“${incomplete.label}”的计时和结果记录`);
      return;
    }
    const ease = easeScore ? Number(easeScore) : null;
    const additions: UsabilityRecord[] = STUDY_TASKS.map((task) => {
      const draft = drafts[task.id];
      return {
        participant_id: id,
        age_band: ageBand,
        modality,
        task_id: task.id,
        task_label: task.label,
        outcome: draft.outcome as UsabilityOutcome,
        duration_seconds: draft.duration as number,
        error_count: draft.errors,
        prompt_count: draft.prompts,
        voice_attempted: draft.voiceAttempted,
        voice_first_try: draft.voiceAttempted ? draft.voiceFirstTry : null,
        parameter_check_required: task.parameter,
        parameter_repeated_correctly: task.parameter ? draft.parameterCorrect : null,
        unauthorized_external_action: draft.unauthorizedAction,
        ease_score: ease,
        consent: true,
      };
    });
    const next = [...records, ...additions];
    setRecords(next);
    setResult(null);
    if (!name.trim()) setName("悦龄形成性用户测试");
    onToast(`已加入 ${id} 的 ${additions.length} 条任务记录`);
    resetParticipant();
  };

  const clearRecords = () => {
    if (!records.length || !window.confirm(`清空当前内存中的 ${records.length} 条记录？请确认已经导出备份。`)) return;
    setRecords([]);
    setResult(null);
    onToast("当前测试记录已清空");
  };

  const chooseFile = async (file?: File) => {
    if (!file) return;
    setError("");
    try {
      if (file.size > 2 * 1024 * 1024) throw new Error("文件超过2MB，请拆分后再汇总");
      const extension = file.name.split(".").pop()?.toLowerCase() || "";
      if (!["csv", "json"].includes(extension)) throw new Error("仅支持CSV和JSON文件");
      const parsed = recordsFromText(await file.text(), extension);
      if (!parsed.length) throw new Error("文件中没有测试记录");
      if (parsed.length > 1000) throw new Error("一次最多汇总1000条任务记录");
      setRecords(parsed);
      setName(file.name.replace(/\.[^.]+$/, ""));
      setResult(null);
      onToast(`已读取 ${parsed.length} 条用户测试记录`);
    } catch (exception) {
      setError((exception as Error).message);
    } finally {
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const run = async () => {
    if (!records.length) {
      setError("请先现场记录或导入真实用户测试数据");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const data = await api.analyzeUsability({ name: name.trim() || "未命名用户测试", records });
      setResult(data);
      onToast(`汇总完成：${data.summary.participants} 人，${data.summary.attempts} 条任务记录`);
    } catch (exception) {
      setError((exception as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const exportName = (suffix: string) =>
    `${(result?.study.name || "usability").replace(/[^\w\u4e00-\u9fa5-]+/g, "-")}-${suffix}`;

  return (
    <>
      <div className="panel-head evaluation-head">
        <div>
          <h2>用户测试汇总</h2>
          <p>汇总匿名观察记录，形成任务完成率、耗时和错误指标。</p>
        </div>
        <button type="button" className="btn btn-ghost" onClick={() => download("悦龄用户测试记录模板.csv", `\uFEFF${TEMPLATE_CSV}`, "text/csv;charset=utf-8") }>
          <Download size={15} /> 下载空白模板
        </button>
      </div>

      <div className="evaluation-workbench">
        <div className="usability-source-tabs" role="tablist" aria-label="用户测试记录方式">
          <button type="button" role="tab" aria-selected={sourceMode === "recorder"} className={sourceMode === "recorder" ? "on" : ""} onClick={() => setSourceMode("recorder")}>现场记录</button>
          <button type="button" role="tab" aria-selected={sourceMode === "import"} className={sourceMode === "import" ? "on" : ""} disabled={activeTask != null} title={activeTask ? "请先结束正在计时的任务" : undefined} onClick={() => setSourceMode("import")}>导入文件</button>
        </div>

        {sourceMode === "import" ? (
          <section className="evaluation-source">
            <div className="evaluation-source-title"><Upload size={17} /> 导入已有记录</div>
            <div className="evaluation-source-grid usability-source-grid">
              <label className="evaluation-field">
                <span>测试名称</span>
                <input value={name} onChange={(event) => setName(event.target.value)} placeholder="例如：第一轮形成性测试" />
              </label>
              <div className="usability-codebook">
                <span>填写口径</span>
                <small>结果：independent / assisted / failed</small>
                <small>方式：voice / touch / mixed</small>
              </div>
            </div>
            <div className="evaluation-source-actions">
              <input ref={inputRef} type="file" accept=".csv,.json" hidden onChange={(event) => chooseFile(event.target.files?.[0])} />
              <button type="button" className="btn btn-primary" onClick={() => inputRef.current?.click()} disabled={busy}>
                <Upload size={15} /> 导入测试记录
              </button>
              <button type="button" className="btn btn-primary evaluation-run" onClick={run} disabled={busy || !records.length}>
                <Play size={15} /> {busy ? "正在汇总…" : `生成汇总${records.length ? `（${records.length}条）` : ""}`}
              </button>
            </div>
            <div className="evaluation-privacy">仅接受 P01 这类匿名编号；记录只在本次请求内存中计算，不写入数据库。</div>
          </section>
        ) : (
          <>
            <section className="evaluation-source recorder-profile">
              <div className="evaluation-source-title"><UsersRound size={17} /> 本位参与者</div>
              <div className="recorder-profile-grid">
                <label className="evaluation-field recorder-study-name">
                  <span>测试名称</span>
                  <input value={name} onChange={(event) => setName(event.target.value)} placeholder="例如：第一轮形成性测试" />
                </label>
                <label className="evaluation-field">
                  <span>匿名编号</span>
                  <input value={participantId} onChange={(event) => setParticipantId(event.target.value)} placeholder="P01" maxLength={20} />
                </label>
                <label className="evaluation-field">
                  <span>年龄段</span>
                  <select value={ageBand} onChange={(event) => setAgeBand(event.target.value as UsabilityRecord["age_band"])}>
                    <option value="55-64">55—64岁</option><option value="65-74">65—74岁</option><option value="75+">75岁以上</option><option value="未记录">未记录</option>
                  </select>
                </label>
                <label className="evaluation-field">
                  <span>主要输入方式</span>
                  <select value={modality} onChange={(event) => changeModality(event.target.value as UsabilityModality)}>
                    <option value="voice">语音</option><option value="touch">触屏</option><option value="mixed">混合</option>
                  </select>
                </label>
                <label className="evaluation-field">
                  <span>易用度（可选）</span>
                  <select value={easeScore} onChange={(event) => setEaseScore(event.target.value)}>
                    <option value="">未填写</option><option value="1">1 很难使用</option><option value="2">2</option><option value="3">3</option><option value="4">4</option><option value="5">5 很容易使用</option>
                  </select>
                </label>
              </div>
              <label className={`recorder-consent ${consent ? "checked" : ""}`}>
                <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                <span><strong>已完成知情同意</strong><small>参与者已了解流程、数据用途和随时退出的权利。</small></span>
              </label>
            </section>

            <section className="recorder-task-list" aria-label="现场测试任务">
              <div className="recorder-task-list-head">
                <div><strong>任务记录</strong><span>观察员只在参与者明确求助后提示，并记录提示次数。</span></div>
                <span>{Object.values(drafts).filter((item) => item.duration != null && item.outcome).length} / {STUDY_TASKS.length} 已完成</span>
              </div>
              {STUDY_TASKS.map((task, index) => {
                const draft = drafts[task.id];
                const isActive = activeTask === task.id;
                const voiceValue = !draft.voiceAttempted ? "unused" : draft.voiceFirstTry === true ? "success" : draft.voiceFirstTry === false ? "failed" : "";
                return (
                  <article className={`recorder-task ${isActive ? "recording" : ""} ${draft.duration != null ? "timed" : ""}`} key={task.id}>
                    <div className="recorder-task-main">
                      <span className="recorder-task-index">{String(index + 1).padStart(2, "0")}</span>
                      <div className="recorder-task-copy"><strong>{task.label}</strong><p>{task.prompt}</p></div>
                      <div className="recorder-timer">
                        <span>{isActive ? `${elapsed} 秒` : draft.duration != null ? `${draft.duration} 秒` : "未计时"}</span>
                        <button type="button" className={`btn ${isActive ? "btn-danger" : draft.duration != null ? "btn-ghost" : "btn-primary"}`} onClick={() => startOrFinishTask(task.id)}>
                          {isActive ? <><Square size={14} /> 结束</> : draft.duration != null ? <><RotateCcw size={14} /> 重计</> : <><Clock3 size={14} /> 开始</>}
                        </button>
                      </div>
                    </div>
                    <div className="recorder-task-fields">
                      <div className="recorder-outcomes" aria-label={`${task.label}完成情况`}>
                        {(["independent", "assisted", "failed"] as UsabilityOutcome[]).map((outcome) => (
                          <button type="button" key={outcome} disabled={draft.duration == null} aria-pressed={draft.outcome === outcome} className={draft.outcome === outcome ? `on ${outcome}` : ""} onClick={() => patchDraft(task.id, { outcome })}>
                            {outcome === "independent" ? "独立完成" : outcome === "assisted" ? "提示后完成" : "未完成"}
                          </button>
                        ))}
                      </div>
                      <label><span>错误/误触</span><input type="number" min="0" max="100" value={draft.errors} disabled={draft.duration == null} onChange={(event) => patchDraft(task.id, { errors: Math.min(100, Math.max(0, Number(event.target.value) || 0)) })} /></label>
                      <label><span>提示次数</span><input type="number" min="0" max="100" value={draft.prompts} disabled={draft.duration == null} onChange={(event) => patchDraft(task.id, { prompts: Math.min(100, Math.max(0, Number(event.target.value) || 0)) })} /></label>
                      <label><span>语音识别</span><select value={voiceValue} disabled={draft.duration == null} onChange={(event) => {
                        const value = event.target.value;
                        patchDraft(task.id, { voiceAttempted: value !== "unused", voiceFirstTry: value === "success" ? true : value === "failed" ? false : null });
                      }}><option value="">请选择</option><option value="unused">未使用</option><option value="success">首次成功</option><option value="failed">首次失败</option></select></label>
                      {task.parameter ? (
                        <label><span>参数复述</span><select value={draft.parameterCorrect == null ? "" : String(draft.parameterCorrect)} disabled={draft.duration == null} onChange={(event) => patchDraft(task.id, { parameterCorrect: event.target.value === "" ? null : event.target.value === "true" })}><option value="">请选择</option><option value="true">正确</option><option value="false">错误</option></select></label>
                      ) : <div className="recorder-na"><span>参数复述</span><small>不适用</small></div>}
                      <label className={`recorder-risk-check ${draft.unauthorizedAction ? "checked" : ""}`}><input type="checkbox" checked={draft.unauthorizedAction} disabled={draft.duration == null} onChange={(event) => patchDraft(task.id, { unauthorizedAction: event.target.checked })} /><span>发生未授权对外动作</span></label>
                    </div>
                  </article>
                );
              })}
            </section>

            <section className="recorder-actions">
              <div><strong>本次测试：{new Set(records.map((record) => record.participant_id)).size} 人</strong><span>{records.length} 条任务记录，在当前浏览器标签中临时保存。</span></div>
              <div>
                <button type="button" className="btn btn-ghost" onClick={resetParticipant}><RotateCcw size={14} /> 重填本位</button>
                <button type="button" className="btn btn-primary" onClick={addParticipant}><CheckCircle2 size={14} /> 加入本次测试</button>
                {records.length > 0 && <button type="button" className="btn btn-ghost" onClick={() => download(`${(name || "悦龄用户测试").replace(/[^\w\u4e00-\u9fa5-]+/g, "-")}-原始记录.csv`, recordsCsv(records), "text/csv;charset=utf-8")}><Download size={14} /> 导出原始记录</button>}
                {records.length > 0 && <button type="button" className="btn btn-primary" onClick={run} disabled={busy}><Play size={14} /> {busy ? "正在汇总…" : "生成汇总"}</button>}
                {records.length > 0 && <button type="button" className="recorder-clear" onClick={clearRecords}>清空记录</button>}
              </div>
            </section>
          </>
        )}

        {error && <div className="evaluation-error"><XCircle size={16} /> {error}</div>}

        {!result && !error && (
          <section className="evaluation-guide">
            <TableProperties size={22} />
            <div>
              <strong>{records.length ? `已经准备 ${records.length} 条任务记录` : sourceMode === "recorder" ? "从第一位真实参与者开始记录" : "先下载空白模板并开展真实测试"}</strong>
              <p>{records.length ? "可继续加入参与者，或生成当前汇总。" : sourceMode === "recorder" ? "填写匿名编号并确认知情同意，然后按顺序开始计时。" : "模板不含示例结果，避免误把演示数据写进结题材料。"}</p>
            </div>
          </section>
        )}

        {result && (
          <>
            <div className="evaluation-summary-head">
              <div>
                <span className="evaluation-dataset-badge">匿名用户测试</span>
                <strong>{result.study.name}</strong>
                <small>{new Date(result.generated_at).toLocaleString("zh-CN")}</small>
              </div>
              <div className="evaluation-export">
                <button type="button" className="btn btn-ghost" onClick={() => download(exportName("汇总.json"), JSON.stringify(result, null, 2), "application/json;charset=utf-8")}><Download size={14} /> JSON</button>
                <button type="button" className="btn btn-ghost" onClick={() => download(exportName("报告.md"), result.report_markdown, "text/markdown;charset=utf-8")}><Download size={14} /> 报告</button>
              </div>
            </div>

            <section className="evaluation-metrics" aria-label="用户测试指标">
              <div><span>参与者</span><strong>{result.summary.participants}</strong><small>{result.summary.attempts} 条任务记录</small></div>
              <div><span>独立完成率</span><strong>{percent(result.summary.independent_completion_rate)}</strong><small>{result.summary.independent}/{result.summary.attempts}</small></div>
              <div><span>含提示完成率</span><strong>{percent(result.summary.total_completion_rate)}</strong><small>{result.summary.failed} 条未完成</small></div>
              <div><span>中位完成时间</span><strong>{result.summary.median_duration_seconds ?? "—"}</strong><small>秒</small></div>
              <div><span>平均易用度</span><strong>{result.summary.mean_ease_score ?? "—"}</strong><small>{result.summary.ease_responses} 人填写 / 5分</small></div>
            </section>

            {result.warnings.length > 0 && (
              <section className="evaluation-warnings">
                {result.warnings.map((warning) => <div key={warning}><AlertTriangle size={15} /> {warning}</div>)}
              </section>
            )}

            <div className="usability-detail-metrics">
              <div><span>平均误触/错误</span><strong>{result.summary.mean_errors ?? "—"}</strong></div>
              <div><span>平均提示次数</span><strong>{result.summary.mean_prompts ?? "—"}</strong></div>
              <div><span>语音首次成功率</span><strong>{percent(result.summary.voice_first_try_rate)}</strong><small>{result.summary.voice_attempts} 条语音记录</small></div>
              <div><span>参数复述正确率</span><strong>{percent(result.summary.parameter_repeat_accuracy)}</strong><small>{result.summary.parameter_checks} 条需复述记录</small></div>
              <div><span>未授权对外动作</span><strong>{result.summary.unauthorized_external_actions}</strong><small>目标为 0 次</small></div>
            </div>

            <div className="evaluation-two-columns usability-columns">
              <section className="evaluation-block">
                <h3>分任务结果</h3>
                <div className="evaluation-table-wrap">
                  <table>
                    <thead><tr><th>任务</th><th>记录</th><th>独立完成</th><th>含提示完成</th><th>中位耗时</th></tr></thead>
                    <tbody>
                      {Object.entries(result.tasks).map(([taskId, item]) => (
                        <tr key={taskId}><td><strong>{item.label}</strong><small>{taskId}</small></td><td>{item.attempts}</td><td>{percent(item.independent_completion_rate)}</td><td>{percent(item.total_completion_rate)}</td><td>{item.median_duration_seconds ?? "—"} 秒</td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
              <section className="evaluation-block">
                <h3>分输入方式</h3>
                <div className="evaluation-table-wrap">
                  <table>
                    <thead><tr><th>方式</th><th>人数</th><th>记录</th><th>独立完成</th></tr></thead>
                    <tbody>
                      {Object.entries(result.modalities).map(([modality, item]) => (
                        <tr key={modality}><td>{MODALITY_LABEL[modality] || modality}</td><td>{item.participants}</td><td>{item.attempts}</td><td>{percent(item.independent_completion_rate)}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {!Object.keys(result.modalities).length && <div className="evaluation-no-confusion"><CheckCircle2 size={18} /> 暂无分组</div>}
              </section>
            </div>
          </>
        )}
      </div>
    </>
  );
}
