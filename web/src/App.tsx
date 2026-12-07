import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight, ArrowUp, Bell, CheckCircle2, CloudSun, Languages, MapPin,
  MessageSquareText, Mic, MicOff, PanelRight, Phone, RefreshCw, Settings, ShieldCheck,
  StickyNote, Utensils, Volume2, VolumeX, WifiOff, X,
} from "lucide-react";
import { api } from "./api";
import { CardView } from "./Cards";
import { CompanionPanel } from "./CompanionPanel";
import { EvaluationPanel } from "./EvaluationPanel";
import { Inspector } from "./Inspector";
import { MobileNav, Sidebar } from "./Sidebar";
import { OrdersPanel, RemindersPanel, ContactsPanel, SettingsPanel } from "./panels";
import { useCompanionCare } from "./useCompanionCare";
import { useReminders } from "./useReminders";
import { useSpeech } from "./useSpeech";
import type { ChatResponse, Health, Message, Pending, Preferences, Understanding } from "./types";

const uid = () =>
  (crypto as any).randomUUID?.() || `m_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;

const nowTime = () => new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });

const EXAMPLES = [
  { icon: Phone, title: "联系家人", text: "给妈妈打个电话", hint: "拨号前会请您确认" },
  { icon: Bell, title: "设置提醒", text: "明天下午三点提醒我吃药", hint: "到时间提醒您" },
  { icon: CloudSun, title: "查询天气", text: "明天天气怎么样", hint: "查看气温和是否下雨" },
  { icon: MapPin, title: "出行帮助", text: "导航去天津站", hint: "打开地图前先确认" },
];

const MORE_EXAMPLES = [
  { icon: MessageSquareText, label: "发短信", text: "给妈妈发短信说我晚点到" },
  { icon: Utensils, label: "点外卖", text: "帮我点一份牛肉面" },
  { icon: StickyNote, label: "记一件事", text: "记一下明天带身份证" },
  { icon: Languages, label: "翻译", text: "把谢谢翻译成英文" },
];

const TITLES: Record<string, { title: string; sub: string }> = {
  chat: { title: "今天需要什么帮助？", sub: "可以说话，也可以打字。" },
  companion: { title: "陪我聊聊", sub: "选一位 AI 伙伴，聊聊今天，或听一小段故事。" },
  orders: { title: "我的订单", sub: "查看已经确认的演示订单。" },
  reminders: { title: "提醒", sub: "查看或取消已经设置的提醒。" },
  contacts: { title: "联系人和常用地址", sub: "保存后，可以直接说“给妈妈打电话”或“送到家”。" },
  evaluation: { title: "项目评测", sub: "核对意图表现，并汇总匿名用户测试记录。" },
  settings: { title: "设置", sub: "调整字号、语音和使用方式。" },
};

type InstallPrompt = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };

export default function App() {
  const [tab, setTab] = useState("chat");
  const [messages, setMessages] = useState<Message[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [booting, setBooting] = useState(true);
  const [offline, setOffline] = useState("");
  const [health, setHealth] = useState<Health | null>(null);
  const [prefs, setPrefs] = useState<Preferences>({});
  const [pending, setPending] = useState<Pending | null>(null);
  const [understanding, setUnderstanding] = useState<Understanding | null>(null);
  const [toasts, setToasts] = useState<Array<{ id: string; text: string }>>([]);
  const [showInspector, setShowInspector] = useState(false);
  const [canInstall, setCanInstall] = useState(false);
  const [installEvent, setInstallEvent] = useState<InstallPrompt | null>(null);
  const [showAll, setShowAll] = useState(false);
  const reminderState = useReminders();
  const companionCare = useCompanionCare();

  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const deviceRef = useRef<Record<string, unknown>>({});
  const installRef = useRef<InstallPrompt | null>(null);
  const sendRef = useRef<(text: string) => void>(() => undefined);
  const voiceReceiver = useRef<((text: string) => void) | null>(null);
  const companionSettingsRef = useRef<HTMLDialogElement>(null);

  const toast = useCallback((text: string) => {
    const id = uid();
    setToasts((list) => [...list, { id, text }]);
    window.setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), 3200);
  }, []);

  const { supported, listening, interim, error: voiceError, voiceOn, setVoiceOn,
    rate: voiceRate, setRate: setVoiceRate, volume: voiceVolume, setVolume: setVoiceVolume,
    start, stop, abort, speak, markInteraction, setError: setVoiceError } = useSpeech((text) => {
      const receiver = voiceReceiver.current;
      voiceReceiver.current = null;
      receiver?.(text);
    });

  const startVoice = (receiver: (text: string) => void) => {
    voiceReceiver.current = receiver;
    window.speechSynthesis?.cancel();
    start();
  };

  const cancelVoice = useCallback(() => {
    voiceReceiver.current = null;
    abort();
  }, [abort]);

  useEffect(() => {
    setVoiceError("");
    return () => {
      cancelVoice();
      if (tab === "companion") window.speechSynthesis?.cancel();
    };
  }, [tab, cancelVoice, setVoiceError]);

  const send = useCallback(async (raw?: string, sidOverride?: string) => {
    const text = (raw ?? input).trim();
    const sid = sidOverride || sessionId;
    if (!text || !sid || loading) return;
    setTab("chat");
    setInput("");
    setLoading(true);
    setOffline("");
    setMessages((list) => [
      ...list,
      { id: uid(), role: "user", text, cards: [], options: [], suggestions: [],
        understanding: null, pending: null, time: nowTime() },
    ]);
    try {
      const res: ChatResponse = await api.chat(sid, text, deviceRef.current);
      applyResponse(res);
    } catch (e) {
      const msg = (e as Error).message || "网络异常";
      setOffline(`连接服务失败：${msg}`);
      setMessages((list) => [
        ...list,
        { id: uid(), role: "assistant", text: `抱歉，暂时连不上助手服务：${msg}。请确认后端已启动。`,
          cards: [], options: [], suggestions: [], understanding: null, pending: null, time: nowTime() },
      ]);
    } finally {
      setLoading(false);
    }
  }, [input, sessionId, loading]);

  useEffect(() => { sendRef.current = send; }, [send]);

  const applyResponse = (res: ChatResponse) => {
    setSessionId(res.session_id || sessionId);
    setMessages((list) => [
      ...list,
      {
        id: uid(), role: "assistant", text: res.reply, cards: res.cards || [],
        options: res.options || [], suggestions: res.suggestions || [],
        understanding: res.understanding, pending: res.pending, time: nowTime(),
      },
    ]);
    setPending(res.pending);
    setUnderstanding(res.understanding);
    if (res.speech) speak(res.speech);
    const cards = res.cards || [];
    if (cards.some((card) => ["reminder", "alarm", "reminder_cancelled"].includes(card.kind))) {
      const cancelled = cards.flatMap((card) => card.kind === "reminder_cancelled" && typeof card.id === "string" ? [card.id] : []);
      void reminderState.changed(cancelled);
    }
    if (cards.some((card) => ["order", "reminder", "alarm", "reminder_cancelled"].includes(card.kind))) {
      api.health().then(setHealth).catch(() => undefined);
    }
  };

  const doAction = async (action: "confirm" | "cancel") => {
    if (!sessionId || loading) return;
    setLoading(true);
    try {
      const res = await api.action(sessionId, action);
      applyResponse(res);
      api.health().then(setHealth).catch(() => undefined);
    } catch (e) {
      toast(`操作失败：${(e as Error).message}`);
    } finally {
      setLoading(false);
    }
  };

  const boot = useCallback(async () => {
    setBooting(true);
    setOffline("");
    try {
      const [h, p] = await Promise.all([api.health(), api.preferences()]);
      setHealth(h);
      setPrefs(p);
      if (p.voice_reply === "false") setVoiceOn(false);
      setVoiceRate(Number(p.voice_rate) || 0.98);
      setVoiceVolume(Number(p.voice_volume) || 1);
      // 电量读取可能在某些浏览器里一直不 resolve，不能阻塞会话初始化
      deviceRef.current = { platform: navigator.platform, online: navigator.onLine };
      try {
        (navigator as any).getBattery?.()
          .then((battery: any) => {
            deviceRef.current = {
              ...deviceRef.current,
              battery: battery ? Math.round(battery.level * 100) : undefined,
            };
          })
          .catch(() => undefined);
      } catch {
        /* ignore */
      }
      const s = await api.newSession();
      setSessionId(s.session_id);
      setPending(null);
      setUnderstanding(null);
      const params = new URLSearchParams(window.location.search);
      const tabParam = params.get("tab");
      if (tabParam && TITLES[tabParam]) setTab(tabParam);
      const prompt = params.get("prompt");
      if (prompt) {
        window.setTimeout(() => send(prompt, s.session_id), 400);
      }
    } catch (e) {
      setOffline((e as Error).message || "无法连接后端服务");
    } finally {
      setBooting(false);
    }
  }, [send, setVoiceOn, setVoiceRate, setVoiceVolume]);

  useEffect(() => {
    boot();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    document.documentElement.classList.toggle("big-font", prefs.big_font === "true");
    document.documentElement.classList.toggle("care-mode", prefs.care_mode === "true");
    document.documentElement.classList.toggle("high-contrast", prefs.high_contrast === "true");
    document.documentElement.classList.toggle("simple-mode", prefs.simple_mode === "true");
  }, [prefs.big_font, prefs.care_mode, prefs.high_contrast, prefs.simple_mode]);

  useEffect(() => {
    if (prefs.simple_mode === "true" && ["orders", "contacts"].includes(tab)) setTab("chat");
  }, [prefs.simple_mode, tab]);

  useEffect(() => {
    const handler = (e: Event) => {
      e.preventDefault();
      setInstallEvent(e as InstallPrompt);
      installRef.current = e as InstallPrompt;
      setCanInstall(true);
    };
    window.addEventListener("beforeinstallprompt", handler);
    const installed = () => setCanInstall(false);
    window.addEventListener("appinstalled", installed);
    return () => {
      window.removeEventListener("beforeinstallprompt", handler);
      window.removeEventListener("appinstalled", installed);
    };
  }, []);

  useEffect(() => {
    if (voiceError) {
      toast(voiceError);
      setVoiceError("");
    }
  }, [voiceError, setVoiceError, toast]);

  const install = async () => {
    const ev = installEvent || installRef.current;
    if (ev) {
      await ev.prompt();
      const choice = await ev.userChoice;
      if (choice.outcome === "accepted") {
        setCanInstall(false);
        toast("正在安装到设备…");
      }
    } else {
      toast("请用浏览器菜单选择「安装应用 / 添加到主屏幕」。");
    }
  };

  const newChat = async () => {
    try {
      const s = await api.newSession();
      setSessionId(s.session_id);
      setMessages([]);
      setPending(null);
      setUnderstanding(null);
      setInput("");
      setTab("chat");
      toast("新对话已开始");
    } catch (e) {
      toast((e as Error).message);
    }
  };

  const savePrefs = async (values: Record<string, string>) => {
    const next = await api.savePreferences(values);
    setPrefs(next);
    api.health().then(setHealth).catch(() => undefined);
  };

  const changeVoiceOn = useCallback((next: boolean) => {
    const message = next ? "语音播报已开启" : "语音播报已关闭";
    setVoiceOn(next);
    toast(message);
    // 状态确认由用户点击直接触发；关闭时也播完这一句，再停止后续自动播报。
    speak(message, { force: true });
  }, [setVoiceOn, speak, toast]);

  const resetDemo = async () => {
    await api.resetDemo();
    void reminderState.changed(reminderState.reminders.map((reminder) => reminder.id));
    const s = await api.newSession();
    setSessionId(s.session_id);
    setMessages([]);
    setPending(null);
    setUnderstanding(null);
    api.health().then(setHealth).catch(() => undefined);
  };

  const deleteReminder = async (id: string) => {
    try {
      await api.deleteReminder(id);
      void reminderState.changed([id]);
      toast("提醒已撤销");
      api.health().then(setHealth).catch(() => undefined);
    } catch (e) {
      toast((e as Error).message);
    }
  };

  const sendFromPanel = (text: string) => {
    setTab("chat");
    window.setTimeout(() => send(text), 60);
  };

  const latestAssistant = [...messages].reverse().find((m) => m.role === "assistant");
  const hasUser = messages.some((m) => m.role === "user");
  const header = TITLES[tab] || TITLES.chat;
  const hour = new Date().getHours();
  const hello = hour < 6 ? "夜深了" : hour < 11 ? "早上好" : hour < 14 ? "中午好" : hour < 18 ? "下午好" : "晚上好";
  const nickname = prefs.nickname || "朋友";
  const simpleMode = prefs.simple_mode === "true";
  const demoMode = prefs.demo_mode === "true";

  useEffect(() => {
    if (!demoMode) {
      setShowInspector(false);
      if (tab === "evaluation") setTab("chat");
    }
  }, [demoMode, tab]);

  return (
    <div className={`app-shell ${demoMode && tab === "chat" ? "demo-mode" : ""}`}>
      <Sidebar active={tab} onChange={setTab} health={health} canInstall={canInstall}
        onInstall={install} onNew={newChat} simpleMode={simpleMode} demoMode={demoMode} />

      <main className="main">
        <header className="topbar">
          <div className="topbar-title">
            <div className="topbar-eyebrow">{hello}，{nickname} · {new Date().toLocaleDateString("zh-CN", { month: "long", day: "numeric", weekday: "long" })}</div>
            {tab === "companion" && !booting ? (
              <div className="companion-heading">
                <h1>{header.title}</h1>
                <button type="button" className="companion-settings-trigger" aria-haspopup="dialog"
                  aria-controls="companion-settings" onClick={(event) => {
                    const dialog = companionSettingsRef.current;
                    if (!dialog || dialog.open) return;
                    if (listening) cancelVoice();
                    event.currentTarget.focus();
                    dialog.showModal();
                  }}><Settings size={17} aria-hidden="true" /> 陪伴设置</button>
              </div>
            ) : <h1>{header.title}</h1>}
            <p>{header.sub}</p>
          </div>
          <div className="topbar-actions">
            {demoMode && <span className="sandbox-chip"><ShieldCheck size={13} /> 答辩演示</span>}
            <button type="button" className={`icon-btn ${voiceOn ? "on" : ""}`} title={voiceOn ? "关闭语音播报" : "开启语音播报"}
              aria-label={voiceOn ? "关闭语音播报" : "开启语音播报"} aria-pressed={voiceOn}
              onClick={() => changeVoiceOn(!voiceOn)}>
              {voiceOn ? <Volume2 size={18} /> : <VolumeX size={18} />}
            </button>
            {demoMode && <button type="button" className={`icon-btn inspector-toggle ${simpleMode ? "simple-hidden" : ""}`} title="查看意图理解"
              onClick={() => setShowInspector(true)}>
              <PanelRight size={18} />
            </button>}
          </div>
        </header>

        {reminderState.alerts.length > 0 && (
          <div className="due-reminders">
            {reminderState.alerts.map((reminder) => (
              <div className="offline-banner due-reminder" role="alert" key={reminder.id}>
                <Bell size={20} aria-hidden="true" />
                <span>时间到了：{reminder.title}</span>
                <button type="button" className="btn btn-ghost" onClick={() => reminderState.dismiss(reminder.id)}>知道了</button>
              </div>
            ))}
          </div>
        )}

        {offline && (
          <div className="offline-banner">
            <WifiOff size={16} />
            <span>未连接后端服务：{offline}</span>
            <button type="button" onClick={boot}><RefreshCw size={14} /> 重试</button>
          </div>
        )}

        {companionCare.due && <div className="companion-greeting">
          <span role="status"><strong>悦龄的每日问候</strong> · 您好，今天过得怎么样？</span>
          <div>
            <button type="button" onClick={() => { companionCare.dismiss(); setTab("companion"); }}>去聊聊</button>
            <button type="button" onClick={companionCare.dismiss}>关闭本次问候</button>
          </div>
        </div>}

        {booting ? (
          <div className="boot-screen">
            <span className="boot-orb">悦</span>
            <div>正在打开悦龄…</div>
            <small>正在连接服务</small>
          </div>
        ) : tab === "companion" ? (
          <CompanionPanel care={companionCare} modelReady={health?.llm?.active === true} settingsRef={companionSettingsRef}
            onAssistant={() => setTab("chat")}
            voice={{ supported, listening, interim, error: voiceError, start: startVoice, stop, cancel: cancelVoice,
              speak, markInteraction }} />
        ) : tab === "chat" ? (
          <div className="chat-layout">
            <div className="chat-scroll" ref={scrollRef}>
              {!hasUser && (
                <section className="hero">
                  <div className="hero-eyebrow">常用帮助</div>
                  <h2>您想做什么？</h2>
                  <p className="hero-sub">
                    可以直接说，也可以从下面选择。打电话、发短信和下单前，我会先请您确认。
                  </p>
                  <div className="example-grid">
                    {EXAMPLES.map(({ icon: Icon, title, text, hint }) => (
                      <button type="button" className="example-card" key={title} onClick={() => send(text)}>
                        <span className="example-icon"><Icon size={19} /></span>
                        <span className="example-main">
                          <strong>{title}</strong>
                          <span>{text}</span>
                          <em>{hint}</em>
                        </span>
                        <ArrowRight size={16} className="example-arrow" />
                      </button>
                    ))}
                  </div>
                  <details className="more-tools">
                    <summary>更多功能</summary>
                    <div className="more-tools-grid">
                      {MORE_EXAMPLES.map(({ icon: Icon, label, text }) => (
                        <button type="button" key={label} onClick={() => send(text)}>
                          <Icon size={16} /> {label}
                        </button>
                      ))}
                    </div>
                  </details>
                  <div className="hero-note">
                    <ShieldCheck size={14} /> 您可以随时取消。演示订单不会扣款。
                  </div>
                </section>
              )}

              {messages.slice(showAll ? 0 : -40).map((m, i, arr) => {
                const isLast = i === arr.length - 1 && m.id === latestAssistant?.id;
                return (
                  <div className={`msg-row ${m.role}`} key={m.id}>
                    {m.role === "assistant" && <span className="avatar assistant">悦</span>}
                    <div className="msg-content">
                      <div className={`bubble ${m.role}`}>
                        <div className="bubble-text">{m.text}</div>
                        {m.cards.length > 0 && (
                          <div className="bubble-cards">
                            {m.cards.map((card, ci) => (
                              <CardView key={ci} card={card} active={!!isLast && !!pending}
                                onAction={doAction} onSend={send} onNavigate={setTab}
                                onDeleteReminder={deleteReminder} onToast={toast} />
                            ))}
                          </div>
                        )}
                        {isLast && m.options.length > 0 && m.cards.length === 0 && (
                          <div className="option-row">
                            {m.options.map((o) => (
                              <button type="button" className="option-chip" key={o.value} onClick={() => send(o.value)}>
                                {o.label}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                      <div className="msg-time">{m.time}</div>
                    </div>
                    {m.role === "user" && <span className="avatar user">{nickname.slice(0, 1)}</span>}
                  </div>
                );
              })}

              {messages.length > 40 && !showAll && (
                <button type="button" className="load-more" onClick={() => setShowAll(true)}>查看更早的对话</button>
              )}

              {loading && (
                <div className="msg-row assistant">
                  <span className="avatar assistant">悦</span>
                  <div className="bubble assistant typing"><span /><span /><span /></div>
                </div>
              )}
            </div>

            <div className="composer-wrap">
              {!!latestAssistant?.suggestions.length && !loading && !pending && (
                <div className="suggestion-row">
                  {latestAssistant.suggestions.slice(0, 4).map((s) => (
                    <button type="button" key={s} onClick={() => send(s)}>{s}</button>
                  ))}
                </div>
              )}
              <div className={`composer ${listening ? "listening" : ""}`}>
                <textarea
                  ref={textareaRef}
                  value={listening && interim ? interim : input}
                  onChange={(e) => {
                    setInput(e.target.value);
                    const el = e.target;
                    el.style.height = "auto";
                    el.style.height = `${Math.min(140, el.scrollHeight)}px`;
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      send();
                    }
                  }}
                  rows={1}
                  placeholder={listening ? "正在聆听，请说…" : "说一句话，例如：明天下午三点提醒我吃药"}
                  disabled={listening}
                />
                <div className="composer-actions">
                  <button type="button" className={`mic-btn ${listening ? "live" : ""}`}
                    title={supported ? (listening ? "停止聆听" : "语音输入") : "当前浏览器不支持语音识别"}
                    onClick={() => {
                      if (!supported) {
                        toast("当前浏览器不支持语音识别，请使用文字输入（Chrome / Edge 手机版支持）。");
                        return;
                      }
                      listening ? stop() : startVoice((text) => sendRef.current(text));
                    }}>
                    {listening ? <MicOff size={19} /> : <Mic size={19} />}
                    {listening && <span className="mic-ring" />}
                  </button>
                  <button type="button" className="send-btn" disabled={!input.trim() || loading} onClick={() => send()}>
                    <ArrowUp size={19} />
                  </button>
                </div>
              </div>
              <div className="composer-hint">
                <span>Enter 发送 · Shift + Enter 换行</span>
                <span className="hint-sep">·</span>
                <span>{supported ? "语音识别由浏览器提供" : "语音识别不可用，可文字输入"}</span>
              </div>
            </div>
          </div>
        ) : (
          <div className="panel-scroll">
            {tab === "orders" && <OrdersPanel onSend={sendFromPanel} onToast={toast} />}
            {tab === "reminders" && <RemindersPanel state={reminderState} onDelete={deleteReminder} onSend={sendFromPanel} onToast={toast} />}
            {tab === "contacts" && <ContactsPanel onToast={toast} />}
            {tab === "evaluation" && demoMode && <EvaluationPanel onToast={toast} />}
            {tab === "settings" && (
              <SettingsPanel health={health} prefs={prefs} voiceOn={voiceOn} onVoiceOn={changeVoiceOn}
                voiceRate={voiceRate} onVoiceRate={setVoiceRate} voiceVolume={voiceVolume} onVoiceVolume={setVoiceVolume}
                onSave={savePrefs} onInstall={install} canInstall={canInstall} onReset={resetDemo} onToast={toast} />
            )}
          </div>
        )}
      </main>

      {demoMode && tab === "chat" && !simpleMode && <Inspector understanding={understanding} pending={pending} health={health} />}

      {showInspector && demoMode && tab === "chat" && !simpleMode && (
        <div className="drawer-overlay" onClick={() => setShowInspector(false)}>
          <div className="drawer" onClick={(e) => e.stopPropagation()}>
            <button type="button" className="drawer-close" onClick={() => setShowInspector(false)}><X size={18} /></button>
            <Inspector understanding={understanding} pending={pending} health={health} />
          </div>
        </div>
      )}

      <MobileNav active={tab} onChange={setTab} simpleMode={simpleMode} demoMode={demoMode} />

      <div className="toast-stack">
        {toasts.map((t) => (
          <div className="toast" key={t.id}><CheckCircle2 size={15} /> {t.text}</div>
        ))}
      </div>
    </div>
  );
}
