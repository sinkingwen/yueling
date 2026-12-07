import { useEffect, useState } from "react";
import {
  AlertCircle, BellRing, Bike, Check, ChevronDown, Clock, Cpu, Database, Download,
  Home, MapPin, Phone, Plus, ReceiptText, RefreshCw, RotateCcw, Save, Server,
  ShieldCheck, Smartphone, Star, Trash2, User, Users,
} from "lucide-react";
import { api } from "./api";
import type { Address, Contact, Health, Order, Preferences } from "./types";
import type { useReminders } from "./useReminders";

const money = (n: number) =>
  `¥${Number(n || 0).toLocaleString("zh-CN", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;

function PanelHead({ title, sub, action }: { title: string; sub: string; action?: React.ReactNode }) {
  return (
    <div className="panel-head">
      <div>
        <h2>{title}</h2>
        <p>{sub}</p>
      </div>
      {action}
    </div>
  );
}

function Empty({ icon: Icon, title, desc, action }: {
  icon: typeof ReceiptText; title: string; desc: string; action?: React.ReactNode;
}) {
  return (
    <div className="panel-empty">
      <span className="panel-empty-icon"><Icon size={26} /></span>
      <div className="panel-empty-title">{title}</div>
      <div className="panel-empty-desc">{desc}</div>
      {action}
    </div>
  );
}

// ---------------------------------------------------------------- 订单
export function OrdersPanel({ onSend, onToast }: { onSend: (t: string) => void; onToast: (m: string) => void }) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      setOrders(await api.orders());
    } catch (e) {
      if (!quiet) onToast(`加载订单失败：${(e as Error).message}`);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(() => load(true), 5000);
    return () => clearInterval(timer);
  }, []);

  const advance = async (id: string) => {
    setBusy(id);
    try {
      const updated = await api.advanceOrder(id);
      setOrders((list) => list.map((o) => (o.id === id ? updated : o)));
      onToast(`演示：${updated.status_label}`);
    } catch (e) {
      onToast((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const cancel = async (id: string) => {
    if (!window.confirm("确定取消这个订单吗？（仅商家接单前可取消）")) return;
    setBusy(id);
    try {
      const updated = await api.cancelOrder(id);
      setOrders((list) => list.map((o) => (o.id === id ? updated : o)));
      onToast("订单已取消");
    } catch (e) {
      onToast((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="panel">
      <PanelHead
        title="我的订单"
        sub="沙箱外卖订单会像真实平台一样流转：接单 → 制作 → 配送 → 送达"
        action={<button type="button" className="btn btn-ghost" onClick={() => load()}><RefreshCw size={15} /> 刷新</button>}
      />
      <div className="panel-note">
        <ShieldCheck size={15} /> 商户、价格与骑手均为演示数据；支付为模拟支付，不会产生真实扣款。
      </div>

      {loading ? (
        <div className="skeleton-list">{[1, 2].map((i) => <div className="skeleton" key={i} />)}</div>
      ) : orders.length === 0 ? (
        <Empty icon={ReceiptText} title="还没有订单" desc="试着说“帮我点一份牛肉面”，我会先给你一份可核对的订单预览。"
          action={<button type="button" className="btn btn-primary" onClick={() => onSend("帮我点一份牛肉面")}>点一份牛肉面</button>} />
      ) : (
        <div className="order-list">
          {orders.map((o) => {
            const open = expanded === o.id;
            return (
              <div className={`order-detail ${o.status === "cancelled" ? "cancelled" : ""}`} key={o.id}>
                <div className="order-detail-head">
                  <div className="order-detail-title">
                    <span className="order-detail-icon"><Bike size={17} /></span>
                    <div>
                      <div>{o.merchant_name}</div>
                      <small>{o.order_no} · {new Date(o.created_at).toLocaleString("zh-CN", { hour12: false })}</small>
                    </div>
                  </div>
                  <span className={`status-pill ${o.status === "delivered" ? "ok" : o.status === "cancelled" ? "muted" : "live"}`}>
                    {o.status === "delivered" ? <Check size={13} /> : <Clock size={13} />}
                    {o.status_label}
                  </span>
                </div>

                <div className="order-detail-items">
                  {o.items.map((it, i) => (
                    <span key={i}>{it.name} ×{it.qty}</span>
                  ))}
                  <strong>{money(o.pricing.total)}</strong>
                </div>

                <div className="mini-stepper">
                  {o.timeline.map((step) => (
                    <span key={step.status} className={`mini-step ${step.done ? "done" : ""} ${step.active ? "active" : ""}`} title={step.detail} />
                  ))}
                </div>

                <div className="order-detail-foot">
                  <button type="button" className="text-btn" onClick={() => setExpanded(open ? null : o.id)}>
                    {open ? "收起" : "订单详情"} <ChevronDown size={14} className={open ? "rotated" : ""} />
                  </button>
                  <div className="order-detail-actions">
                    {o.status !== "delivered" && o.status !== "cancelled" && (
                      <button type="button" className="btn btn-small" disabled={busy === o.id} onClick={() => advance(o.id)}>
                        <RefreshCw size={13} /> 推进状态（演示）
                      </button>
                    )}
                    {o.status === "created" && (
                      <button type="button" className="btn btn-small danger" disabled={busy === o.id} onClick={() => cancel(o.id)}>
                        取消订单
                      </button>
                    )}
                  </div>
                </div>

                {open && (
                  <div className="order-expanded">
                    <div className="stepper vertical">
                      {o.timeline.map((step) => (
                        <div key={step.status} className={`step ${step.done ? "done" : ""} ${step.active ? "active" : ""}`}>
                          <span className="dot">{step.done ? <Check size={12} /> : ""}</span>
                          <div>
                            <div className="step-label">{step.label}</div>
                            <div className="step-detail">{step.detail}</div>
                          </div>
                        </div>
                      ))}
                    </div>
                    <div className="order-meta-grid">
                      <div><span>配送地址</span><strong>{o.address}</strong></div>
                      <div><span>备注</span><strong>{o.note || "无"}</strong></div>
                      <div><span>商品小计</span><strong>{money(o.pricing.items_total)}</strong></div>
                      <div><span>配送 + 包装</span><strong>{money(o.pricing.delivery_fee + o.pricing.packaging_fee)}</strong></div>
                      {o.pricing.discount > 0 && <div><span>优惠</span><strong>-{money(o.pricing.discount)}</strong></div>}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- 提醒
function defaultWhen(): string {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:00`;
}

export function RemindersPanel({ state, onDelete, onSend, onToast }: {
  state: ReturnType<typeof useReminders>;
  onDelete: (id: string) => Promise<void>;
  onSend: (text: string) => void;
  onToast: (message: string) => void;
}) {
  const [title, setTitle] = useState("");
  const [when, setWhen] = useState(defaultWhen());
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const { reminders, checkedAt, syncError, permission, changed, enable } = state;

  const add = async () => {
    if (!title.trim() || !when) {
      onToast("请填写提醒事项和时间");
      return;
    }
    const due = new Date(when);
    if (!(due.getTime() > Date.now())) {
      onToast("请设置晚于现在的提醒时间");
      return;
    }
    setSaving(true);
    try {
      await api.addReminder(title.trim(), due.toISOString());
      setTitle("");
      setShowForm(false);
      onToast("提醒已保存，请保持悦龄页面打开");
      await changed();
    } catch (e) {
      onToast((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const active = reminders.filter((reminder) => reminder.status === "active" && Date.parse(reminder.due_at) > Date.now());
  const done = reminders.filter((reminder) => !active.includes(reminder));

  return (
    <div className="panel">
      <PanelHead
        title="提醒与待办"
        sub="请保持悦龄页面打开并连接服务端。关闭网页后不会收到网页提醒。"
        action={<button type="button" className="btn btn-primary" onClick={() => setShowForm((v) => !v)}><Plus size={15} /> 新建</button>}
      />
      <div className="reminder-row">
        {permission === "default" && <button type="button" className="btn btn-ghost" onClick={enable}><BellRing size={16} /> 开启系统通知</button>}
        {permission === "granted" ? "已允许系统通知" : permission === "denied" ? "浏览器已阻止通知；仍可在页面内查看提醒。" : "到点会在页面内显示提醒。"}
      </div>
      {syncError && <p role="status">暂时无法同步提醒，请检查服务端连接。</p>}
      {showForm && (
        <div className="inline-form">
          <input aria-label="提醒事项" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="提醒事项，例如：给妈妈回电话" />
          <input aria-label="提醒时间" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
          <button type="button" className="btn btn-primary" disabled={saving} onClick={add}>保存</button>
        </div>
      )}

      {!checkedAt && !syncError ? <div className="skeleton" /> : (
        <>
          <div className="reminder-group-title">接下来 <span>{active.length}</span></div>
          {active.length === 0 ? (
            <Empty icon={BellRing} title="没有待办提醒" desc="说“明天下午三点提醒我开会”，我会直接帮你设好。"
              action={<button type="button" className="btn btn-primary" onClick={() => onSend("明天下午三点提醒我开会")}>试一句</button>} />
          ) : (
            <div className="reminder-grid">
              {active.map((r) => (
                <div className="reminder-tile" key={r.id}>
                  <div className="reminder-tile-time"><Clock size={15} /> {r.due_text}</div>
                  <div className="reminder-tile-title">{r.title}</div>
                  <button type="button" className="icon-btn subtle" onClick={() => onDelete(r.id)} title="取消提醒"><Trash2 size={16} /></button>
                </div>
              ))}
            </div>
          )}
          {done.length > 0 && (
            <>
              <div className="reminder-group-title muted">历史提醒 <span>{done.length}</span></div>
              {done.map((r) => (
                <div className="reminder-row muted" key={r.id}>
                  <span><Clock size={14} /> {r.due_text}</span>
                  <span>{r.title}</span>
                  <span className="badge">{r.status === "cancelled" ? "已取消" : "已到时间"}</span>
                </div>
              ))}
            </>
          )}
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- 联系人
export function ContactsPanel({ onToast }: { onToast: (m: string) => void }) {
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [tab, setTab] = useState<"contacts" | "addresses">("contacts");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [relation, setRelation] = useState("");
  const [label, setLabel] = useState("");
  const [detail, setDetail] = useState("");
  const [defaultAddr, setDefaultAddr] = useState(false);
  const [showForm, setShowForm] = useState(false);

  const load = async () => {
    try {
      const [c, a] = await Promise.all([api.contacts(), api.addresses()]);
      setContacts(c);
      setAddresses(a);
    } catch (e) {
      onToast((e as Error).message);
    }
  };
  useEffect(() => { load(); }, []);

  const addContact = async () => {
    if (!name.trim() || !phone.trim()) {
      onToast("请填写称呼和手机号");
      return;
    }
    try {
      await api.addContact({ name: name.trim(), phone: phone.trim(), relation: relation.trim() });
      setName(""); setPhone(""); setRelation(""); setShowForm(false);
      await load();
      onToast("联系人已保存，可以直接说“给TA打电话”");
    } catch (e) {
      onToast((e as Error).message);
    }
  };

  const addAddress = async () => {
    if (!label.trim() || !detail.trim()) {
      onToast("请填写地址名称和详细地址");
      return;
    }
    try {
      await api.addAddress({ label: label.trim(), detail: detail.trim(), is_default: defaultAddr });
      setLabel(""); setDetail(""); setDefaultAddr(false); setShowForm(false);
      await load();
      onToast("地址已保存");
    } catch (e) {
      onToast((e as Error).message);
    }
  };

  const delContact = async (id: string) => {
    if (!window.confirm("删除这个联系人？")) return;
    try { await api.deleteContact(id); await load(); } catch (e) { onToast((e as Error).message); }
  };
  const delAddress = async (id: string) => {
    if (!window.confirm("删除这个地址？")) return;
    try { await api.deleteAddress(id); await load(); } catch (e) { onToast((e as Error).message); }
  };

  return (
    <div className="panel">
      <PanelHead
        title="联系人与地址"
        sub="语音里的“妈妈”“公司”会解析到这里保存的对象，执行前还会复述确认。"
        action={<button type="button" className="btn btn-primary" onClick={() => setShowForm((v) => !v)}><Plus size={15} /> 添加</button>}
      />

      <div className="segmented">
        <button type="button" className={tab === "contacts" ? "on" : ""} onClick={() => setTab("contacts")}>
          <Users size={15} /> 联系人 {contacts.length}
        </button>
        <button type="button" className={tab === "addresses" ? "on" : ""} onClick={() => setTab("addresses")}>
          <MapPin size={15} /> 地址 {addresses.length}
        </button>
      </div>

      {showForm && tab === "contacts" && (
        <div className="inline-form">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="称呼，例如妈妈" />
          <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="手机号" />
          <input value={relation} onChange={(e) => setRelation(e.target.value)} placeholder="关系（可选）" />
          <button type="button" className="btn btn-primary" onClick={addContact}>保存</button>
        </div>
      )}
      {showForm && tab === "addresses" && (
        <div className="inline-form">
          <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="名称，例如公司" />
          <input value={detail} onChange={(e) => setDetail(e.target.value)} placeholder="详细地址" />
          <label className="check"><input type="checkbox" checked={defaultAddr} onChange={(e) => setDefaultAddr(e.target.checked)} /> 设为默认</label>
          <button type="button" className="btn btn-primary" onClick={addAddress}>保存</button>
        </div>
      )}

      {tab === "contacts" ? (
        <div className="contact-grid">
          {contacts.map((c) => (
            <div className="contact-card" key={c.id}>
              <span className="avatar" style={{ background: c.color }}>{c.name.slice(0, 1)}</span>
              <div className="contact-main">
                <div className="contact-name">
                  {c.name}
                  {c.relation && <span className="badge">{c.relation}</span>}
                  {c.favorite && <Star size={13} className="star" fill="currentColor" />}
                </div>
                <div className="contact-phone"><Phone size={13} /> {c.phone}</div>
                {!!c.alias.length && <div className="contact-alias">别名：{c.alias.join("、")}</div>}
              </div>
              <button type="button" className="icon-btn subtle" onClick={() => delContact(c.id)}><Trash2 size={15} /></button>
            </div>
          ))}
        </div>
      ) : (
        <div className="address-grid">
          {addresses.map((a) => (
            <div className="address-card" key={a.id}>
              <span className="address-icon"><Home size={17} /></span>
              <div className="contact-main">
                <div className="contact-name">
                  {a.label}
                  {a.is_default && <span className="badge badge-green">默认</span>}
                </div>
                <div className="address-detail">{a.detail}</div>
                {a.contact_name && <div className="contact-alias">{a.contact_name} {a.phone}</div>}
              </div>
              <button type="button" className="icon-btn subtle" onClick={() => delAddress(a.id)}><Trash2 size={15} /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- 设置
export function SettingsPanel({ health, prefs, voiceOn, onVoiceOn, voiceRate, onVoiceRate, voiceVolume, onVoiceVolume, onSave, onInstall, canInstall, onReset, onToast }: {
  health: Health | null;
  prefs: Preferences;
  voiceOn: boolean;
  onVoiceOn: (v: boolean) => void;
  voiceRate: number;
  onVoiceRate: (v: number) => void;
  voiceVolume: number;
  onVoiceVolume: (v: number) => void;
  onSave: (values: Record<string, string>) => Promise<void>;
  onInstall: () => void;
  canInstall: boolean;
  onReset: () => Promise<void>;
  onToast: (m: string) => void;
}) {
  const [nickname, setNickname] = useState(prefs.nickname || "");
  const [city, setCity] = useState(prefs.city || "北京");
  const [bigFont, setBigFont] = useState(prefs.big_font === "true");
  const [careMode, setCareMode] = useState(prefs.care_mode === "true");
  const [highContrast, setHighContrast] = useState(prefs.high_contrast === "true");
  const [simpleMode, setSimpleMode] = useState(prefs.simple_mode === "true");
  const [demoMode, setDemoMode] = useState(prefs.demo_mode === "true");
  const [demoSaving, setDemoSaving] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setNickname(prefs.nickname || "");
    setCity(prefs.city || "北京");
    setBigFont(prefs.big_font === "true");
    setCareMode(prefs.care_mode === "true");
    setHighContrast(prefs.high_contrast === "true");
    setSimpleMode(prefs.simple_mode === "true");
    setDemoMode(prefs.demo_mode === "true");
  }, [prefs]);

  const save = async () => {
    setSaving(true);
    try {
      await onSave({
        nickname, city, big_font: String(bigFont), voice_reply: String(voiceOn),
        care_mode: String(careMode), high_contrast: String(highContrast), simple_mode: String(simpleMode),
        voice_rate: voiceRate.toFixed(2), voice_volume: voiceVolume.toFixed(2), demo_mode: String(demoMode),
      });
      onToast("设置已保存");
    } catch (e) {
      onToast((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const toggleDemoMode = async () => {
    if (demoSaving) return;
    const previous = demoMode;
    const next = !previous;
    setDemoMode(next);
    setDemoSaving(true);
    try {
      await onSave({ demo_mode: String(next) });
      onToast(next ? "答辩与评测功能已开启" : "答辩与评测功能已关闭");
    } catch (e) {
      setDemoMode(previous);
      onToast(`保存失败：${(e as Error).message}`);
    } finally {
      setDemoSaving(false);
    }
  };

  const reset = async () => {
    if (!window.confirm("清空所有演示订单、提醒、备忘与任务记录？（联系人和地址保留）")) return;
    try {
      await onReset();
      onToast("演示数据已清空");
    } catch (e) {
      onToast((e as Error).message);
    }
  };

  return (
    <div className="panel">
      <PanelHead title="设置" sub="偏好、服务状态与数据管理" />

      <div className="settings-grid">
        <section className="settings-card demo-settings">
          <div className="demo-settings-copy">
            <h3><Cpu size={16} /> 答辩与评测</h3>
            <p className="settings-desc">开启后显示意图、参数和风险等级，并可进行语料评测与用户测试汇总。</p>
          </div>
          <label className="switch-row demo-settings-switch">
            <span>
              显示答辩与评测功能
              <small>{demoMode ? "已开启，可从导航栏进入评测" : "当前关闭，不影响日常使用"}</small>
            </span>
            <button
              type="button"
              className={`switch ${demoMode ? "on" : ""}`}
              onClick={toggleDemoMode}
              disabled={demoSaving}
              aria-label="显示答辩与评测功能"
              aria-pressed={demoMode}
            >
              <span />
            </button>
          </label>
        </section>

        <section className="settings-card care-settings">
          <h3><ShieldCheck size={16} /> 照护模式</h3>
          <p className="settings-desc">一键启用大字、高对比度、简化导航和较慢语速，适合长辈或视力、操作能力受限时使用。</p>
          <label className="switch-row">
            <span>启用照护模式<small>保留对话、提醒和设置三个主要入口</small></span>
            <button type="button" className={`switch ${careMode ? "on" : ""}`} onClick={() => {
              const next = !careMode;
              setCareMode(next);
              if (next) {
                setBigFont(true);
                setHighContrast(true);
                setSimpleMode(true);
                onVoiceRate(0.82);
              }
            }} aria-label="照护模式"><span /></button>
          </label>
          <label className="switch-row">
            <span>高对比度<small>加深文字、边框与按钮颜色</small></span>
            <button type="button" className={`switch ${highContrast ? "on" : ""}`} onClick={() => setHighContrast((v) => !v)} aria-label="高对比度"><span /></button>
          </label>
          <label className="switch-row">
            <span>简化导航<small>隐藏订单、联系人和调试入口</small></span>
            <button type="button" className={`switch ${simpleMode ? "on" : ""}`} onClick={() => setSimpleMode((v) => !v)} aria-label="简化导航"><span /></button>
          </label>
        </section>

        <section className="settings-card">
          <h3><User size={16} /> 个人信息</h3>
          <label className="form-row">
            <span>称呼</span>
            <input value={nickname} onChange={(e) => setNickname(e.target.value)} placeholder="怎么称呼你" />
          </label>
          <label className="form-row">
            <span>默认城市</span>
            <input value={city} onChange={(e) => setCity(e.target.value)} placeholder="北京" />
          </label>
          <label className="switch-row">
            <span>大字模式<small>放大对话与卡片文字</small></span>
            <button type="button" className={`switch ${bigFont ? "on" : ""}`} onClick={() => setBigFont((v) => !v)} aria-label="大字模式">
              <span />
            </button>
          </label>
          <label className="range-row">
            <span>播报语速 <strong>{voiceRate.toFixed(2)}×</strong></span>
            <input type="range" min="0.5" max="1.5" step="0.05" value={voiceRate}
              onChange={(e) => onVoiceRate(Number(e.target.value))} aria-label="播报语速" />
          </label>
          <label className="range-row">
            <span>播报音量 <strong>{Math.round(voiceVolume * 100)}%</strong></span>
            <input type="range" min="0" max="1" step="0.05" value={voiceVolume}
              onChange={(e) => onVoiceVolume(Number(e.target.value))} aria-label="播报音量" />
          </label>
          <label className="switch-row">
            <span>语音播报<small>助手回复时朗读</small></span>
            <button type="button" className={`switch ${voiceOn ? "on" : ""}`} onClick={() => onVoiceOn(!voiceOn)} aria-label="语音播报" aria-pressed={voiceOn}>
              <span />
            </button>
          </label>
          <button type="button" className="btn btn-primary" onClick={save} disabled={saving}>
            <Save size={15} /> {saving ? "保存中…" : "保存个人与显示设置"}
          </button>
        </section>

        <section className="settings-card">
          <h3><Server size={16} /> 服务状态</h3>
          <div className="status-row"><span className="live-dot on" /> 服务连接 <strong>正常</strong></div>
          <div className="status-row"><Database size={14} /> 已保存
            <strong>{health?.stats?.contacts || 0} 联系人 · {health?.stats?.reminders || 0} 提醒 · {health?.stats?.orders || 0} 订单</strong>
          </div>
          {demoMode && (
            <div className="demo-details">
              <div className="status-row"><Cpu size={14} /> 理解方式
                <strong>{health?.llm?.active ? `本地规则 + ${health.llm.model}` : "本地规则"}</strong>
              </div>
              <div className="status-row"><ShieldCheck size={14} /> 操作保护 <strong>风险分级 + 执行前确认</strong></div>
            </div>
          )}
          <div className="status-foot">版本 v{health?.version || "2.0.0"} · {health?.app || "悦龄助手"}</div>
        </section>

        <section className="settings-card">
          <h3><Smartphone size={16} /> 安装到手机</h3>
          <p className="settings-desc">
            用手机浏览器打开本页面，选择「添加到主屏幕」即可像原生 App 一样使用。
            若需要真正的 APK，可按文档用 Capacitor / Expo 打包。
          </p>
          <button type="button" className="btn btn-primary" onClick={onInstall} disabled={!canInstall}>
            <Download size={15} /> {canInstall ? "立即安装" : "已安装或浏览器不支持"}
          </button>
          <div className="settings-hint">iPhone：Safari → 分享 → 添加到主屏幕；Android：Chrome → 菜单 → 安装应用。</div>
        </section>

        <section className="settings-card">
          <h3><AlertCircle size={16} /> 数据与隐私</h3>
          <p className="settings-desc">
            订单、提醒与联系人都保存在本机后端 SQLite 中。语音识别由浏览器/系统提供，
            本应用不保存原始录音；对话上下文只保留必要槽位，可在服务端重启后过期。
          </p>
          <button type="button" className="btn btn-danger" onClick={reset}>
            <RotateCcw size={15} /> 清空演示数据
          </button>
        </section>
      </div>
    </div>
  );
}
