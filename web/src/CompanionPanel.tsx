import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { ArrowRight, BookOpen, Check, Coffee, MessageCircle, Mic, MicOff, Volume2 } from "lucide-react";
import { api } from "./api";
import type { CompanionReply, CompanionRole, CompanionTopic, CompanionTurn } from "./api";
import type { useCompanionCare } from "./useCompanionCare";

const TOPIC_KEY = "yueling:companion:topic";
const TOPICS: Record<CompanionTopic, string> = { pingshu: "评书", opera: "戏曲", gardening: "养花", walking: "散步" };
const ROLES = [
  { id: "friend", name: "老友", hint: "慢慢聊，听您说", icon: MessageCircle,
    intro: "您好，我是 AI 老友。今天有什么想说的？不着急，慢慢讲。", starter: "今天有点闷" },
  { id: "storyteller", name: "故事员", hint: "一小段故事，接着听", icon: BookOpen,
    intro: "您好，我是 AI 故事员。我先讲一小段，您可以接着听，也可以换一个。", starter: "讲个故事" },
  { id: "daily", name: "生活伙伴", hint: "聊聊今天的安排", icon: Coffee,
    intro: "您好，我是 AI 生活伙伴。我们可以聊聊今天，或者挑一件待会儿想做的小事。", starter: "今天做点什么" },
] as const;

function savedTopic(): CompanionTopic | null {
  try {
    const value = localStorage.getItem(TOPIC_KEY);
    return value && Object.prototype.hasOwnProperty.call(TOPICS, value) ? value as CompanionTopic : null;
  } catch { return null; }
}

type Props = {
  care: ReturnType<typeof useCompanionCare>;
  modelReady: boolean;
  settingsRef: RefObject<HTMLDialogElement | null>;
  onAssistant: () => void;
  voice: { supported: boolean; listening: boolean; interim: string; error: string;
    start: (receiver: (text: string) => void) => void; stop: () => void; cancel: () => void;
    speak: (text: string, options?: { force?: boolean }) => void; markInteraction: () => void };
};

export function CompanionPanel({ care, modelReady, settingsRef, onAssistant, voice }: Props) {
  const [role, setRole] = useState<CompanionRole>("friend");
  const [turns, setTurns] = useState<CompanionTurn[]>([]);
  const [last, setLast] = useState<CompanionReply | null>(null);
  const [input, setInput] = useState("");
  const [topic, setTopic] = useState(savedTopic);
  const [topicDraft, setTopicDraft] = useState<CompanionTopic | "">(topic ?? "");
  const [timeDraft, setTimeDraft] = useState(care.time || "09:00");
  const [cloud, setCloud] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [settingsNote, setSettingsNote] = useState("");
  const requestRef = useRef<AbortController | null>(null);
  const contextTurns = useRef<CompanionTurn[]>([]);
  const transcriptRef = useRef<HTMLDivElement>(null);
  const speakRef = useRef(voice.speak);
  speakRef.current = voice.speak;
  const active = ROLES.find((item) => item.id === role)!;

  useEffect(() => () => requestRef.current?.abort(), []);
  useEffect(() => {
    if (care.time) setTimeDraft(care.time);
  }, [care.time]);
  useEffect(() => {
    const sync = (event: StorageEvent) => {
      if (event.key !== TOPIC_KEY && event.key !== null) return;
      if (requestRef.current) {
        requestRef.current.abort();
        setTurns((items) => items.slice(0, -1));
      }
      requestRef.current = null;
      contextTurns.current = [];
      setLoading(false);
      const next = savedTopic();
      setTopic(next);
      setTopicDraft(next ?? "");
      setLast((state) => state && { ...state, preference_offer: null });
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  useEffect(() => {
    const box = transcriptRef.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [turns, loading]);

  const send = async (raw: string) => {
    const text = raw.trim().slice(0, 500);
    if (!text || requestRef.current) return;
    voice.markInteraction();
    const controller = new AbortController();
    requestRef.current = controller;
    setLoading(true);
    setError("");
    setInput("");
    setTurns((items) => [...items.slice(-19), { role: "user", content: text }]);
    try {
      const useModel = modelReady && cloud && role !== "storyteller";
      const result = await api.companion({ role, text, topic, history: useModel ? contextTurns.current : [],
        story_step: last?.story_step ?? 0, cloud: useModel }, controller.signal);
      if (controller.signal.aborted) return;
      setLast(result);
      setTurns((items) => [...items, { role: "assistant", content: result.reply }]);
      contextTurns.current = [...contextTurns.current, { role: "user" as const, content: text },
        { role: "assistant" as const, content: result.reply }].slice(-6);
      speakRef.current(result.reply);
    } catch {
      if (controller.signal.aborted) return;
      setTurns((items) => items.slice(0, -1));
      setInput(text);
      setError("暂时连不上陪伴服务，您可以重试。");
    } finally {
      if (requestRef.current === controller) {
        requestRef.current = null;
        setLoading(false);
      }
    }
  };

  const switchRole = (next: CompanionRole) => {
    if (next === role) return;
    voice.cancel();
    window.speechSynthesis?.cancel();
    contextTurns.current = [];
    setRole(next);
    setTurns([]);
    setLast(null);
    setInput("");
    setError("");
  };

  const saveTopic = (next: CompanionTopic | null) => {
    try {
      if (next) localStorage.setItem(TOPIC_KEY, next);
      else localStorage.removeItem(TOPIC_KEY);
    } catch {
      setSettingsNote("当前浏览器不能保存偏好，请检查浏览器设置。");
      return;
    }
    if (topic && next !== topic) contextTurns.current = [];
    setTopic(next);
    setTopicDraft(next ?? "");
    setLast((state) => state && { ...state, preference_offer: null });
    setSettingsNote(next ? `已记住：${TOPICS[next]}` : "已删除聊天偏好。");
  };

  const saveCare = (time: string) => setSettingsNote(care.save(time)
    ? (time ? `已设置每天 ${time} 问候。` : "已关闭每日问候。")
    : "无法保存问候时间，请检查时间或浏览器设置。");

  return <><div className="panel-scroll">
    <div className="companion">
      <section aria-labelledby="companion-roles">
        <h2 id="companion-roles">想和谁聊聊？</h2>
        <div className="companion-roles">
          {ROLES.map(({ id, name, hint, icon: Icon }) => <button type="button" key={id}
            className="companion-role" aria-pressed={role === id} disabled={loading || voice.listening}
            onClick={() => switchRole(id)}>
            <Icon size={22} aria-hidden="true" />
            <span><strong>{name}</strong><small>{hint}</small></span>
            {id === role && <Check className="companion-check" size={18} aria-hidden="true" />}
          </button>)}
        </div>
      </section>

      <section className="companion-card companion-chat" aria-labelledby="companion-chat-title">
        <header className="companion-chat-header">
          <h2 id="companion-chat-title">AI {active.name}</h2>
          <span>{last?.source === "model" ? "模型回复" : "内置对话"}</span>
        </header>
        <div className="companion-transcript" ref={transcriptRef} role="log" aria-label="陪伴对话">
          <p className="companion-line assistant">{active.intro}</p>
          {turns.map((turn, index) => <p key={index} className={`companion-line ${turn.role}`}>
            <span className="sr-only">{turn.role === "user" ? "您：" : `${active.name}：`}</span>{turn.content}
          </p>)}
          {loading && <p className="companion-hint">正在回复…</p>}
        </div>
        {last?.preference_offer && <div className="companion-offer">
          <p>记住您喜欢{TOPICS[last.preference_offer]}，下次也能聊这个？</p>
          <button type="button" disabled={loading || voice.listening} onClick={() => saveTopic(last.preference_offer)}>记住这个偏好</button>
          <button type="button" disabled={loading || voice.listening} onClick={() => setLast({ ...last, preference_offer: null })}>不用记</button>
        </div>}
        <div className="companion-actions">
          {(turns.length ? (last?.suggestions || []) : [active.starter]).map((text) =>
            <button type="button" key={text} disabled={loading || voice.listening} onClick={() => void send(text)}>{text}</button>)}
          {last?.handoff && <button type="button" disabled={loading} onClick={onAssistant}>回生活助手 <ArrowRight size={17} /></button>}
          <button type="button" disabled={loading || voice.listening} onClick={() => voice.speak(last?.reply || active.intro, { force: true })}>
            <Volume2 size={17} /> 朗读</button>
        </div>
        <form className="companion-composer" onSubmit={(event) => { event.preventDefault(); void send(input); }}>
          <input aria-label="和陪伴角色聊天" value={input} onChange={(event) => setInput(event.target.value)} maxLength={500}
            disabled={voice.listening} placeholder={voice.listening ? "正在听您说…" : "输入您想说的话"} />
          <button type="button" disabled={loading || !voice.supported} aria-pressed={voice.listening}
            onClick={() => voice.listening ? voice.stop() : voice.start((text) => void send(text))}>
            {voice.listening ? <MicOff size={18} /> : <Mic size={18} />}{voice.listening ? "停止" : "说话"}</button>
          <button type="submit" className="companion-primary" disabled={loading || voice.listening || !input.trim()}>发送</button>
        </form>
        {(error || voice.error || voice.interim || !voice.supported) && <p className="companion-hint" role="status">
          {error || voice.error || voice.interim || "当前浏览器不支持语音输入，可以打字聊天。"}</p>}
      </section>

    </div>
  </div>
    <dialog ref={settingsRef} className="companion-dialog" id="companion-settings"
      aria-labelledby="companion-settings-title" onClose={() => {
        setTopicDraft(topic ?? "");
        setTimeDraft(care.time || "09:00");
        setSettingsNote("");
      }}>
      <div className="companion companion-settings">
        <header className="companion-dialog-header">
          <h2 id="companion-settings-title">陪伴设置</h2>
          <button type="button" onClick={() => settingsRef.current?.close()}>返回聊天</button>
        </header>
        <div className="companion-settings-grid">
          <div>
            <h3>聊天偏好</h3>
            <p>只在此浏览器记住一项偏好，不保存完整聊天记录。</p>
            <form className="companion-settings-row" onSubmit={(event) => { event.preventDefault(); if (topicDraft) saveTopic(topicDraft); }}>
              <select aria-label="想记住的聊天偏好" value={topicDraft} disabled={loading || voice.listening}
                onChange={(event) => setTopicDraft(event.target.value as CompanionTopic | "")}>
                <option value="" disabled>选择一项</option>
                {Object.entries(TOPICS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
              </select>
              <button type="submit" disabled={!topicDraft || topicDraft === topic || loading || voice.listening}>保存偏好</button>
              {topic && <button type="button" disabled={loading || voice.listening} onClick={() => saveTopic(null)}>删除偏好</button>}
            </form>
            <p className="companion-hint">{topic ? `已记住：${TOPICS[topic]}` : "尚未保存偏好"}</p>
          </div>
          <div>
            <h3>每日问候</h3>
            <p>到约定时间后，打开悦龄网页即可看到问候；不会发锁屏通知。</p>
            <form className="companion-settings-row" onSubmit={(event) => { event.preventDefault(); saveCare(timeDraft); }}>
              <input type="time" aria-label="每日问候时间" required value={timeDraft} onChange={(event) => setTimeDraft(event.target.value)} />
              <button type="submit" disabled={!timeDraft || timeDraft === care.time}>{care.time ? "保存时间" : "开启问候"}</button>
              {care.time && <button type="button" onClick={() => saveCare("")}>关闭问候</button>}
            </form>
            <p className="companion-hint">{care.time ? `已开启 · 每天 ${care.time}` : "未开启"}</p>
          </div>
        </div>
        <label className="companion-cloud"><input type="checkbox" checked={cloud && modelReady}
          disabled={!modelReady || loading || voice.listening} onChange={(event) => setCloud(event.target.checked)} />
          <span><strong>允许模型自由聊天</strong><small>{modelReady
            ? "开启后，部分陪伴回复会将最近对话和已保存偏好发送给模型服务。请勿输入敏感信息。"
            : "模型未配置，当前可用内置对话。"}</small></span></label>
        {settingsNote && <p className="companion-hint" role="status">{settingsNote}</p>}
      </div>
    </dialog>
  </>;
}
