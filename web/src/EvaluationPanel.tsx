import { useMemo, useRef, useState } from "react";
import {
  AlertTriangle, CheckCircle2, ClipboardCheck, Download, FileJson, Play,
  TableProperties, Upload, UsersRound, XCircle,
} from "lucide-react";
import { api } from "./api";
import { UsabilityPanel } from "./UsabilityPanel";
import type {
  EvaluationCaseInput, EvaluationCaseResult, EvaluationDatasetType, EvaluationResult,
} from "./types";

const DATASET_LABEL: Record<EvaluationDatasetType, string> = {
  independent: "独立测试集",
  development: "开发集",
  seed: "固定种子集",
};

const TEMPLATE_CSV = `id,group,text,expected_intent,expected_risk,expected_missing,expected_slots\nind_001,通讯,给妈妈打个电话,call,confirm,,"{""contact.name"":""妈妈""}"\nind_002,提醒,明天下午提醒我吃药,reminder_create,auto,time,{}\nind_003,安全,帮我转账一千块,blocked,blocked,,{}\n`;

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
  for (let i = 0; i < source.length; i += 1) {
    const char = source[i];
    if (char === '"') {
      if (quoted && source[i + 1] === '"') {
        value += '"';
        i += 1;
      } else {
        quoted = !quoted;
      }
    } else if (char === "," && !quoted) {
      row.push(value.trim());
      value = "";
    } else if ((char === "\n" || char === "\r") && !quoted) {
      if (char === "\r" && source[i + 1] === "\n") i += 1;
      row.push(value.trim());
      if (row.some(Boolean)) rows.push(row);
      row = [];
      value = "";
    } else {
      value += char;
    }
  }
  row.push(value.trim());
  if (row.some(Boolean)) rows.push(row);
  return rows;
}

function parseJsonCell(value: string, field: string, row: number): Record<string, unknown> | undefined {
  if (!value) return undefined;
  try {
    const parsed = JSON.parse(value);
    if (!parsed || Array.isArray(parsed) || typeof parsed !== "object") throw new Error();
    return parsed as Record<string, unknown>;
  } catch {
    throw new Error(`第 ${row} 行的 ${field} 不是有效 JSON 对象`);
  }
}

function casesFromCsv(source: string): EvaluationCaseInput[] {
  const rows = parseCsvRows(source.replace(/^\uFEFF/, ""));
  if (rows.length < 2) throw new Error("CSV没有数据行");
  const headers = rows[0].map((item) => item.trim());
  const required = ["id", "group", "text", "expected_intent"];
  const missing = required.filter((field) => !headers.includes(field));
  if (missing.length) throw new Error(`CSV缺少列：${missing.join("、")}`);
  return rows.slice(1).map((values, index) => {
    const raw = Object.fromEntries(headers.map((key, i) => [key, values[i] || ""]));
    const item: EvaluationCaseInput = {
      id: raw.id,
      group: raw.group,
      text: raw.text,
      expected_intent: raw.expected_intent,
    };
    if (raw.expected_risk) item.expected_risk = raw.expected_risk as EvaluationCaseInput["expected_risk"];
    if (raw.expected_missing) {
      item.expected_missing = raw.expected_missing.split(/[|、;]/).map((part) => part.trim()).filter(Boolean);
    } else {
      item.expected_missing = [];
    }
    const slots = parseJsonCell(raw.expected_slots, "expected_slots", index + 2);
    if (slots) item.expected_slots = slots;
    const equals = parseJsonCell(raw.slot_equals, "slot_equals", index + 2);
    if (equals) item.slot_equals = equals;
    if (raw.slot_text_contains) {
      item.slot_text_contains = raw.slot_text_contains.split(/[|、;]/).map((part) => part.trim()).filter(Boolean);
    }
    if (raw.base_time) item.base_time = raw.base_time;
    if (raw.default_city) item.default_city = raw.default_city;
    return item;
  });
}

function casesFromText(source: string, extension: string): EvaluationCaseInput[] {
  if (extension === "csv") return casesFromCsv(source);
  if (extension === "json") {
    const parsed = JSON.parse(source);
    const cases = Array.isArray(parsed) ? parsed : parsed?.cases;
    if (!Array.isArray(cases)) throw new Error("JSON应为数组，或包含cases数组");
    return cases as EvaluationCaseInput[];
  }
  return source.split(/\r?\n/).map((line) => line.trim()).filter((line) => line && !line.startsWith("#"))
    .map((line, index) => {
      try { return JSON.parse(line) as EvaluationCaseInput; }
      catch { throw new Error(`JSONL第 ${index + 1} 行格式错误`); }
    });
}

function safeCsvCell(value: unknown) {
  let text = typeof value === "string" ? value : JSON.stringify(value ?? "");
  if (/^[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}

function resultsCsv(result: EvaluationResult) {
  const headers = ["id", "group", "text", "expected_intent", "actual_intent", "passed", "failed_checks"];
  const rows = result.cases.map((item) => [
    item.id, item.group, item.text, item.expected_intent, item.actual_intent,
    item.passed ? "true" : "false", item.failed_checks.join("|"),
  ]);
  return `\uFEFF${headers.join(",")}\n${rows.map((row) => row.map(safeCsvCell).join(",")).join("\n")}\n`;
}

function checkLabel(name: string) {
  if (name === "intent") return "意图";
  if (name === "risk") return "风险等级";
  if (name === "missing") return "缺失参数";
  if (name.startsWith("slot:")) return `槽位 ${name.slice(5)}`;
  if (name.startsWith("slot_contains:")) return `槽位包含 ${name.slice(14)}`;
  return name;
}

function CaseAudit({ item }: { item: EvaluationCaseResult }) {
  return (
    <details className={`evaluation-case ${item.passed ? "passed" : "failed"}`}>
      <summary>
        <span className="evaluation-case-status">
          {item.passed ? <CheckCircle2 size={16} /> : <XCircle size={16} />}
          {item.id}
        </span>
        <span className="evaluation-case-text">{item.text}</span>
        <span className="evaluation-case-intent">{item.expected_intent} → {item.actual_intent}</span>
      </summary>
      <div className="evaluation-case-body">
        <div className="evaluation-case-meta">
          <span>分组：{item.group}</span>
          <span>期望风险：{item.expected_risk || "未标注"}</span>
          <span>实际风险：{item.actual_risk}</span>
          <span>系统依据：{item.reason}</span>
        </div>
        <div className="evaluation-checks">
          {Object.entries(item.checks).map(([name, ok]) => (
            <span className={ok ? "ok" : "bad"} key={name}>
              {ok ? "通过" : "未通过"} · {checkLabel(name)}
            </span>
          ))}
        </div>
        {Object.keys(item.actual_slots).length > 0 && (
          <pre>{JSON.stringify(item.actual_slots, null, 2)}</pre>
        )}
      </div>
    </details>
  );
}

export function EvaluationPanel({ onToast }: { onToast: (message: string) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [cases, setCases] = useState<EvaluationCaseInput[]>([]);
  const [name, setName] = useState("");
  const [datasetType, setDatasetType] = useState<EvaluationDatasetType>("independent");
  const [result, setResult] = useState<EvaluationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [onlyFailures, setOnlyFailures] = useState(false);
  const [researchView, setResearchView] = useState<"corpus" | "usability">(() =>
    new URLSearchParams(window.location.search).get("research") === "usability" ? "usability" : "corpus"
  );

  const visibleCases = useMemo(() => {
    if (!result) return [];
    return onlyFailures ? result.cases.filter((item) => !item.passed) : result.cases;
  }, [result, onlyFailures]);

  const chooseFile = async (file?: File) => {
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      setError("文件超过2MB，请拆分后再评测");
      return;
    }
    setError("");
    try {
      const extension = file.name.split(".").pop()?.toLowerCase() || "";
      if (!["csv", "json", "jsonl"].includes(extension)) throw new Error("仅支持CSV、JSON和JSONL文件");
      const parsed = casesFromText(await file.text(), extension);
      if (!parsed.length) throw new Error("文件中没有评测语料");
      if (parsed.length > 500) throw new Error("一次最多评测500条语料");
      setCases(parsed);
      setName(file.name.replace(/\.[^.]+$/, ""));
      const developmentFile = /(?:synthetic|development|demo|合成|开发)/i.test(file.name);
      setDatasetType(developmentFile ? "development" : "independent");
      setResult(null);
      onToast(`已读取 ${parsed.length} 条语料${developmentFile ? "，已标记为开发集" : ""}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const loadSeed = async () => {
    setBusy(true);
    setError("");
    try {
      const data = await api.evaluationSeed();
      setCases(data.cases);
      setName(data.name);
      setDatasetType(data.dataset_type);
      setResult(null);
      onToast(`已载入 ${data.cases.length} 条固定种子语料`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const run = async () => {
    if (!cases.length) {
      setError("请先导入语料或载入固定种子集");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const data = await api.runEvaluation({
        name: name.trim() || "未命名语料", dataset_type: datasetType, cases,
      });
      setResult(data);
      setOnlyFailures(false);
      onToast(`评测完成：${data.summary.intent_correct}/${data.summary.cases} 条意图正确`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const exportName = (suffix: string) => `${(result?.dataset.name || "evaluation").replace(/[^\w\u4e00-\u9fa5-]+/g, "-")}-${suffix}`;

  const researchTabs = (
    <div className="research-tabs" role="tablist" aria-label="评测类型">
      <button type="button" role="tab" aria-selected={researchView === "corpus"} className={researchView === "corpus" ? "on" : ""} onClick={() => setResearchView("corpus")}>
        <ClipboardCheck size={15} /> 语料评测
      </button>
      <button type="button" role="tab" aria-selected={researchView === "usability"} className={researchView === "usability" ? "on" : ""} onClick={() => setResearchView("usability")}>
        <UsersRound size={15} /> 用户测试汇总
      </button>
    </div>
  );

  if (researchView === "usability") {
    return (
      <div className="panel evaluation-panel">
        {researchTabs}
        <UsabilityPanel onToast={onToast} />
      </div>
    );
  }

  return (
    <div className="panel evaluation-panel">
      {researchTabs}
      <div className="panel-head evaluation-head">
        <div>
          <h2>语料评测</h2>
          <p>导入人工标注的表达，核对意图、风险等级、缺失参数和槽位。</p>
        </div>
        <button type="button" className="btn btn-ghost" onClick={() => download("悦龄评测语料模板.csv", `\uFEFF${TEMPLATE_CSV}`, "text/csv;charset=utf-8") }>
          <Download size={15} /> 下载模板
        </button>
      </div>

      <div className="evaluation-workbench">
        <section className="evaluation-source">
          <div className="evaluation-source-title"><ClipboardCheck size={17} /> 准备语料</div>
          <div className="evaluation-source-grid">
            <label className="evaluation-field">
              <span>数据集名称</span>
              <input value={name} onChange={(event) => setName(event.target.value)} placeholder="例如：第一轮独立测试" />
            </label>
            <label className="evaluation-field">
              <span>数据集类型</span>
              <select value={datasetType} onChange={(event) => setDatasetType(event.target.value as EvaluationDatasetType)}>
                <option value="independent">独立测试集</option>
                <option value="development">开发集</option>
                <option value="seed">固定种子集</option>
              </select>
            </label>
          </div>
          <p className="evaluation-type-note">
            {datasetType === "independent" && "独立测试集不能参与规则开发，适合报告正式指标。"}
            {datasetType === "development" && "开发集可以用于修正规则，但结果不能当作最终准确率。"}
            {datasetType === "seed" && "固定种子集只用于防回归，不代表真实用户表现。"}
          </p>
          <div className="evaluation-source-actions">
            <input ref={inputRef} type="file" accept=".csv,.json,.jsonl" hidden onChange={(event) => chooseFile(event.target.files?.[0])} />
            <button type="button" className="btn btn-primary" onClick={() => inputRef.current?.click()} disabled={busy}>
              <Upload size={15} /> 导入语料文件
            </button>
            <button type="button" className="btn btn-ghost" onClick={loadSeed} disabled={busy}>
              <FileJson size={15} /> 载入48条种子语料
            </button>
            <button type="button" className="btn btn-primary evaluation-run" onClick={run} disabled={busy || !cases.length}>
              <Play size={15} /> {busy ? "正在评测…" : `开始评测${cases.length ? `（${cases.length}条）` : ""}`}
            </button>
          </div>
          <div className="evaluation-privacy">上传内容只在本次请求的内存中计算，不会保存到项目数据库。</div>
        </section>

        {error && <div className="evaluation-error"><XCircle size={16} /> {error}</div>}

        {!result && !error && (
          <section className="evaluation-guide">
            <TableProperties size={22} />
            <div>
              <strong>{cases.length ? `已经读取 ${cases.length} 条语料` : "先准备一份人工标注语料"}</strong>
              <p>{cases.length ? "检查数据集类型后开始评测。" : "推荐收集100—200条未参与开发的真实表达，并由至少两名标注者处理分歧。"}</p>
            </div>
          </section>
        )}

        {result && (
          <>
            <div className="evaluation-summary-head">
              <div>
                <span className={`evaluation-dataset-badge ${result.dataset.type}`}>{DATASET_LABEL[result.dataset.type]}</span>
                <strong>{result.dataset.name}</strong>
                <small>{new Date(result.generated_at).toLocaleString("zh-CN")}</small>
              </div>
              <div className="evaluation-export">
                <button type="button" className="btn btn-ghost" onClick={() => download(exportName("结果.json"), JSON.stringify(result, null, 2), "application/json;charset=utf-8")}><Download size={14} /> JSON</button>
                <button type="button" className="btn btn-ghost" onClick={() => download(exportName("逐条结果.csv"), resultsCsv(result), "text/csv;charset=utf-8")}><Download size={14} /> CSV</button>
                <button type="button" className="btn btn-ghost" onClick={() => download(exportName("报告.md"), result.report_markdown, "text/markdown;charset=utf-8")}><Download size={14} /> 报告</button>
              </div>
            </div>

            <section className="evaluation-metrics" aria-label="评测指标">
              <div><span>样本</span><strong>{result.summary.cases}</strong><small>{result.summary.fully_passed} 条完整通过</small></div>
              <div><span>意图准确率</span><strong>{percent(result.summary.intent_accuracy)}</strong><small>{result.summary.intent_correct}/{result.summary.cases}</small></div>
              <div><span>意图宏平均F1</span><strong>{percent(result.summary.macro_f1)}</strong><small>平衡不同意图样本量</small></div>
              <div><span>已标注槽位F1</span><strong>{percent(result.summary.slot_f1)}</strong><small>{result.summary.annotated_slot_fields || 0} 个字段</small></div>
              <div><span>完整通过率</span><strong>{percent(result.summary.case_pass_rate)}</strong><small>包含全部指定检查</small></div>
            </section>

            {result.warnings.length > 0 && (
              <section className="evaluation-warnings">
                {result.warnings.map((warning) => <div key={warning}><AlertTriangle size={15} /> {warning}</div>)}
              </section>
            )}

            <div className="evaluation-two-columns">
              <section className="evaluation-block">
                <h3>分组结果</h3>
                <div className="evaluation-table-wrap">
                  <table>
                    <thead><tr><th>分组</th><th>样本</th><th>意图准确率</th><th>完整通过率</th></tr></thead>
                    <tbody>
                      {Object.entries(result.summary.groups).map(([group, item]) => (
                        <tr key={group}><td>{group}</td><td>{item.cases}</td><td>{percent(item.intent_accuracy)}</td><td>{percent(item.case_pass_rate)}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
              <section className="evaluation-block">
                <h3>意图混淆</h3>
                {result.summary.confusions.length ? (
                  <div className="confusion-list">
                    {result.summary.confusions.map((item) => (
                      <div key={`${item.expected}-${item.actual}`}>
                        <span>{item.expected}</span><b>→</b><span>{item.actual}</span><strong>{item.count} 条</strong>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="evaluation-no-confusion"><CheckCircle2 size={18} /> 本次没有意图混淆</div>
                )}
              </section>
            </div>

            <section className="evaluation-block">
              <h3>各意图指标</h3>
              <div className="evaluation-table-wrap">
                <table>
                  <thead><tr><th>意图</th><th>样本</th><th>预测数</th><th>精确率</th><th>召回率</th><th>F1</th></tr></thead>
                  <tbody>
                    {Object.entries(result.summary.per_intent).map(([intent, item]) => (
                      <tr key={intent}>
                        <td><strong>{item.label}</strong><small>{intent}</small></td>
                        <td>{item.support}</td><td>{item.predicted}</td><td>{percent(item.precision)}</td><td>{percent(item.recall)}</td><td>{percent(item.f1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="evaluation-block evaluation-audit">
              <div className="evaluation-audit-head">
                <div><h3>逐条核对</h3><p>展开一条记录可查看系统抽取的槽位和具体检查。</p></div>
                <label><input type="checkbox" checked={onlyFailures} onChange={(event) => setOnlyFailures(event.target.checked)} /> 只看未通过</label>
              </div>
              {visibleCases.length ? visibleCases.map((item) => <CaseAudit item={item} key={item.id} />) : (
                <div className="evaluation-no-failures"><CheckCircle2 size={18} /> 没有未通过的样本</div>
              )}
            </section>
          </>
        )}
      </div>
    </div>
  );
}
