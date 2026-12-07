import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle, ArrowUpRight, BadgeCheck, BedDouble, Bell, Bike, Building2, Car,
  Check, ChevronRight, Clock, CloudRain, CloudSnow, CloudSun, Copy, ExternalLink,
  Languages, MapPin, MessageSquareText, Music, Navigation, Phone, ReceiptText,
  Search, ShieldAlert, ShoppingBag, Sparkles, Star, Sun, Timer, Trash2, Utensils,
  Wallet, X, Zap,
} from "lucide-react";
import type { Card } from "./types";

interface Props {
  card: Card;
  active: boolean;
  onAction: (name: "confirm" | "cancel") => void;
  onSend: (text: string) => void;
  onNavigate: (tab: string) => void;
  onDeleteReminder: (id: string) => void;
  onToast: (msg: string) => void;
}

const money = (n: number) =>
  `¥${Number(n || 0).toLocaleString("zh-CN", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;

const KIND_ICON: Record<string, typeof Phone> = {
  call: Phone, sms: MessageSquareText, navigate: Navigation, ride: Car,
  music: Music, app: Sparkles, emergency: AlertTriangle,
};

function ActionRow({ children }: { children: React.ReactNode }) {
  return <div className="card-actions">{children}</div>;
}

function Primary({ children, onClick }: { children: React.ReactNode; onClick: () => void }) {
  return (
    <button type="button" className="btn btn-primary" onClick={onClick}>
      {children}
    </button>
  );
}

function Ghost({ children, onClick }: { children: React.ReactNode; onClick: () => void }) {
  return (
    <button type="button" className="btn btn-ghost" onClick={onClick}>
      {children}
    </button>
  );
}

function LinkBtn({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a className="btn btn-primary" href={href}>
      {children}
      <ArrowUpRight size={15} />
    </a>
  );
}

export function CardView(props: Props) {
  const { card, active } = props;
  const c = card as any;
  switch (c.kind) {
    case "order_preview":
      return <OrderPreview c={c} active={active} onAction={props.onAction} onSend={props.onSend} />;
    case "order":
      return <OrderCard c={c} onNavigate={props.onNavigate} />;
    case "confirm_action":
      return <ConfirmAction c={c} active={active} onAction={props.onAction} />;
    case "device_action":
      return <DeviceAction c={c} onToast={props.onToast} />;
    case "reminder":
    case "alarm":
      return <ReminderCard c={c} onDelete={props.onDeleteReminder} />;
    case "reminder_list":
      return <ReminderList c={c} />;
    case "weather":
      return <WeatherCard c={c} />;
    case "emergency":
      return <EmergencyCard c={c} />;
    case "policy":
      return <PolicyCard c={c} />;
    case "note":
      return <NoteCard c={c} />;
    case "translate":
      return <TranslateCard c={c} />;
    case "answer":
      return <AnswerCard c={c} />;
    case "platform_handoff":
      return <PlatformCard c={c} />;
    case "search":
      return <SearchCard c={c} />;
    case "timer":
      return <TimerCard c={c} />;
    case "schedule":
      return <ScheduleCard c={c} />;
    case "app":
      return <AppCard c={c} />;
    case "status":
      return <StatusCard c={c} />;
    case "datetime":
      return <DatetimeCard c={c} />;
    default:
      return (
        <div className="mini-card">
          <div className="mini-card-title">{c.title || "执行结果"}</div>
          <pre className="json-mini">{JSON.stringify(c, null, 2)}</pre>
        </div>
      );
  }
}

function OrderPreview({ c, active, onAction, onSend }: {
  c: any; active: boolean; onAction: Props["onAction"]; onSend: Props["onSend"];
}) {
  const p = c.pricing || {};
  return (
    <div className="card order-preview">
      <div className="order-head">
        <div className="merchant-avatar">{String(c.merchant?.name || "店").slice(0, 1)}</div>
        <div className="order-head-main">
          <div className="merchant-name">{c.merchant?.name}</div>
          <div className="merchant-meta">
            <span className="rating"><Star size={13} fill="currentColor" /> {c.merchant?.rating}</span>
            <span>月售 {c.merchant?.monthly_sales}</span>
            <span>{c.merchant?.distance_km} km</span>
            <span className="eta"><Clock size={13} /> {c.merchant?.delivery_min} 分钟</span>
          </div>
        </div>
        <span className="badge badge-sandbox">沙箱商家</span>
      </div>

      <div className="order-items">
        {c.items?.map((item: any, i: number) => (
          <div className="order-item" key={`${item.name}-${i}`}>
            <span className="qty">×{item.qty}</span>
            <span className="name">{item.name}</span>
            <span className="price">{money(item.subtotal)}</span>
          </div>
        ))}
      </div>

      <div className="price-box">
        <div><span>商品小计</span><span>{money(p.items_total)}</span></div>
        <div><span>配送费</span><span>{money(p.delivery_fee)}</span></div>
        <div><span>包装费</span><span>{money(p.packaging_fee)}</span></div>
        {p.discount > 0 && <div className="discount"><span>满减优惠</span><span>-{money(p.discount)}</span></div>}
        <div className="total"><span>合计</span><span>{money(p.total)}</span></div>
      </div>

      <div className="delivery-row">
        <MapPin size={15} />
        <div>
          <div className="delivery-label">送到 {c.address?.label}</div>
          <div className="delivery-detail">{c.address?.detail}</div>
        </div>
      </div>
      {c.note && <div className="note-line">备注：{c.note}</div>}
      <div className="sandbox-line">
        <Wallet size={14} /> {c.payment} · 预计 {c.eta_minutes} 分钟送达 · {c.platform}
      </div>

      {active ? (
        <ActionRow>
          <Primary onClick={() => onAction("confirm")}>
            <Check size={16} /> 确认下单 · {money(p.total)}
          </Primary>
          <Ghost onClick={() => onAction("cancel")}>取消</Ghost>
          <Ghost onClick={() => onSend("送到公司")}>换个地址</Ghost>
        </ActionRow>
      ) : (
        <div className="card-ended">该订单预览已结束</div>
      )}
    </div>
  );
}

function OrderCard({ c, onNavigate }: { c: any; onNavigate: (tab: string) => void }) {
  return (
    <div className="card order-card">
      <div className="order-card-top">
        <div>
          <div className="order-no">订单 {c.order_no}</div>
          <div className="order-merchant">{c.merchant_name} · {money(c.pricing?.total)}</div>
        </div>
        <span className={`status-pill ${c.status === "delivered" ? "ok" : "live"}`}>
          {c.status === "delivered" ? <BadgeCheck size={14} /> : <Bike size={14} />}
          {c.status_label}
        </span>
      </div>

      <div className="stepper">
        {(c.timeline || []).map((step: any, i: number) => (
          <div key={step.status} className={`step ${step.done ? "done" : ""} ${step.active ? "active" : ""}`}>
            <span className="dot">{step.done ? <Check size={12} /> : i + 1}</span>
            <span className="step-label">{step.label}</span>
          </div>
        ))}
      </div>

      <div className="order-summary">
        {(c.items || []).map((it: any, i: number) => (
          <span key={i}>{it.name}×{it.qty}</span>
        ))}
      </div>
      <div className="eta-text">{c.eta_text} · 送到 {String(c.address || "").slice(0, 28)}</div>
      <ActionRow>
        <Ghost onClick={() => onNavigate("orders")}>
          <ReceiptText size={15} /> 查看订单详情
        </Ghost>
      </ActionRow>
    </div>
  );
}

function ConfirmAction({ c, active, onAction }: { c: any; active: boolean; onAction: Props["onAction"] }) {
  const Icon = KIND_ICON[c.action] || ShieldAlert;
  return (
    <div className="card confirm-card">
      <div className="confirm-title">
        <span className="icon-bubble"><Icon size={18} /></span>
        <span>{c.title || "请确认操作"}</span>
      </div>
      <div className="field-list">
        {(c.fields || []).map((f: any, i: number) => (
          <div className="field" key={i}>
            <span className="field-label">{f.label}</span>
            <span className="field-value">{f.value}</span>
          </div>
        ))}
      </div>
      <div className="confirm-note">
        <Zap size={14} /> 这是对外操作，确认后才会执行，最后一步由你在系统应用中完成。
      </div>
      {active ? (
        <ActionRow>
          <Primary onClick={() => onAction("confirm")}><Check size={16} /> 确认</Primary>
          <Ghost onClick={() => onAction("cancel")}><X size={15} /> 取消</Ghost>
        </ActionRow>
      ) : (
        <div className="card-ended">该确认已结束</div>
      )}
    </div>
  );
}

function DeviceAction({ c, onToast }: { c: any; onToast: (s: string) => void }) {
  const Icon = KIND_ICON[c.action] || Sparkles;
  const isMap = c.action === "navigate" || c.action === "ride";
  const agent = navigator.userAgent;
  const isHarmony = /HarmonyOS|OpenHarmony/i.test(agent);
  const isAppleMobile = /iPhone|iPad|iPod/i.test(agent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  let mapAppLink: string | undefined;
  if (isMap) {
    if (isHarmony) mapAppLink = c.deep_link;
    else if (isAppleMobile) mapAppLink = c.app_links?.ios;
    else if (/Android/i.test(agent)) mapAppLink = c.app_links?.android;
  }
  return (
    <div className="card device-card">
      <div className="confirm-title">
        <span className={`icon-bubble ${c.action === "call" ? "green" : c.action === "sms" ? "blue" : "amber"}`}>
          <Icon size={18} />
        </span>
        <span>{c.title || "已准备好"}</span>
      </div>
      {c.action === "call" && (
        <div className="device-main">
          <div className="device-name">{c.name || c.contact?.name || "号码"}</div>
          <div className="device-phone">{c.phone}</div>
        </div>
      )}
      {c.action === "sms" && (
        <>
          <div className="field-list">
            <div className="field"><span className="field-label">收件人</span><span className="field-value">{c.name} · {c.phone}</span></div>
            <div className="field"><span className="field-label">内容</span><span className="field-value">{c.body}</span></div>
          </div>
        </>
      )}
      {c.action === "music" && <div className="device-main"><div className="device-name">{c.query ? `搜索「${c.query}」` : "打开音乐应用"}</div></div>}
      {isMap && <div className="device-main"><div className="device-name">{c.destination}</div></div>}
      {c.hint && <div className="device-hint">{c.hint}</div>}
      <ActionRow>
        {isMap ? (
          <>
            {mapAppLink && <LinkBtn href={mapAppLink}>{isHarmony ? "尝试打开高德地图" : "打开高德地图 App"}</LinkBtn>}
            {(c.web_url || c.deep_link) && <LinkBtn href={c.web_url || c.deep_link}>打开网页版地图</LinkBtn>}
          </>
        ) : c.deep_link ? (
          <LinkBtn href={c.deep_link}>{c.action === "call" ? "打开拨号" : c.action === "sms" ? "打开短信" : "打开应用"}</LinkBtn>
        ) : null}
        {c.phone && (
          <Ghost onClick={() => {
            navigator.clipboard?.writeText(String(c.phone));
            onToast("号码已复制");
          }}>
            <Copy size={15} /> 复制号码
          </Ghost>
        )}
      </ActionRow>
      {mapAppLink && <div className="device-hint">如果没有跳转，请点「打开网页版地图」。</div>}
    </div>
  );
}

function ReminderCard({ c, onDelete }: { c: any; onDelete: (id: string) => void }) {
  return (
    <div className="card reminder-card">
      <div className="reminder-icon"><Bell size={20} /></div>
      <div className="reminder-main">
        <div className="reminder-time">{c.due_text}</div>
        <div className="reminder-title">{c.title}</div>
        <div className="reminder-meta">已保存 · 请保持悦龄页面打开</div>
      </div>
      <button type="button" className="icon-btn subtle" title="撤销提醒" onClick={() => onDelete(c.id)}>
        <Trash2 size={17} />
      </button>
    </div>
  );
}

function ReminderList({ c }: { c: any }) {
  const items = c.items || [];
  return (
    <div className="card list-card">
      <div className="list-head"><Bell size={17} /> {c.title || "提醒"} <span className="count">{items.length}</span></div>
      {items.length === 0 ? (
        <div className="empty-line">暂时没有提醒</div>
      ) : (
        items.map((r: any, i: number) => (
          <div className="list-row" key={r.id || i}>
            <span className="list-time">{r.due_text}</span>
            <span className="list-title">{r.title}</span>
            {r.status === "cancelled" && <span className="badge">已取消</span>}
          </div>
        ))
      )}
    </div>
  );
}

function WeatherCard({ c }: { c: any }) {
  const cond = String(c.condition || "");
  const Icon = cond.includes("雨") ? CloudRain : cond.includes("雪") ? CloudSnow : cond.includes("晴") ? Sun : CloudSun;
  return (
    <div className="card weather-card">
      <div className="weather-top">
        <div>
          <div className="weather-city">{c.city} · {c.date_label}</div>
          <div className="weather-cond">{cond}，{c.tip}</div>
        </div>
        <Icon size={54} className="weather-icon" />
      </div>
      <div className="weather-temp">
        {c.temp_high}<span>°</span>
        <small>/ {c.temp_low}°</small>
      </div>
      <div className="weather-chips">
        {c.precip_prob != null && <span>降水概率 {c.precip_prob}%</span>}
        {c.humidity != null && <span>湿度 {c.humidity}%</span>}
        <span>风 {c.wind}</span>
        <span className="muted-chip">{c.source}</span>
      </div>
    </div>
  );
}

function AnswerCard({ c }: { c: any }) {
  return (
    <div className="card answer-card">
      <div className="answer-head">
        <span className="icon-bubble"><Sparkles size={18} /></span>
        <div>
          <div className="answer-title">{c.title || "悦龄回答"}</div>
          <div className="answer-meta">{c.source}{c.model ? ` · ${c.model}` : ""}</div>
        </div>
      </div>
      <div className="answer-text">{c.text}</div>
      {c.url && (
        <a className="text-link" href={c.url} target="_blank" rel="noreferrer">
          在网页中继续搜索 <ExternalLink size={13} />
        </a>
      )}
    </div>
  );
}

function PlatformCard({ c }: { c: any }) {
  return (
    <div className="card platform-card">
      <div className="platform-head">
        <span className="platform-logo">{String(c.platform_name || "平").slice(0, 1)}</span>
        <div className="platform-head-main">
          <div className="platform-name">去{c.platform_name}下单</div>
          <div className="platform-meta">深链跳转 · 不代下单 · 不接触支付凭据</div>
        </div>
        <span className="badge badge-sandbox">平台 App</span>
      </div>
      <div className="platform-query">
        <Search size={15} />
        <span>{c.query ? `搜索：${c.query}` : "打开平台首页"}</span>
      </div>
      {c.address?.label && (
        <div className="platform-address"><MapPin size={14} /> 参考地址：{c.address.label}</div>
      )}
      <div className="platform-note">{c.note}</div>
      <div className="card-actions">
        <a className="btn btn-primary" href={c.deep_link}>打开{c.platform_name} App <ArrowUpRight size={15} /></a>
        <a className="btn btn-ghost" href={c.web_url} target="_blank" rel="noreferrer">打开网页 <ExternalLink size={14} /></a>
      </div>
      <div className="sandbox-line">
        当前为深链交接，未调用平台下单 API；商户授权后可改为 API 下单。
      </div>
    </div>
  );
}

function EmergencyCard({ c }: { c: any }) {
  return (
    <div className="card emergency-card">
      <div className="emergency-title"><AlertTriangle size={20} /> {c.title}</div>
      <div className="emergency-warning">{c.warning}</div>
      <div className="emergency-numbers">
        {(c.numbers || []).map((n: any) => (
          <a href={n.deep_link} key={n.phone} className="emergency-number">
            <span>{n.label}</span>
            <strong>{n.phone}</strong>
            <Phone size={18} />
          </a>
        ))}
      </div>
      {!!(c.contacts || []).length && (
        <div className="emergency-contacts">
          <span>紧急联系人</span>
          {c.contacts.map((p: any) => (
            <a key={p.phone} href={p.deep_link}>{p.name} · {p.phone}</a>
          ))}
        </div>
      )}
    </div>
  );
}

function PolicyCard({ c }: { c: any }) {
  return (
    <div className="card policy-card">
      <div className="policy-title"><ShieldAlert size={19} /> {c.title}</div>
      <div className="policy-message">{c.message}</div>
      <div className="policy-foot">高风险操作已被策略层拦截，没有调用任何工具。</div>
    </div>
  );
}

function NoteCard({ c }: { c: any }) {
  return (
    <div className="card note-card">
      <div className="note-head"><Sparkles size={16} /> 已记下</div>
      <div className="note-content">{c.content}</div>
    </div>
  );
}

function TranslateCard({ c }: { c: any }) {
  return (
    <div className="card translate-card">
      <div className="translate-head"><Languages size={17} /> {c.target_name} · {c.source}</div>
      <div className="translate-source">{c.text}</div>
      {c.result ? <div className="translate-result">{c.result}</div> : null}
      {c.url && <a className="text-link" href={c.url} target="_blank" rel="noreferrer">打开在线翻译 <ExternalLink size={13} /></a>}
    </div>
  );
}

function SearchCard({ c }: { c: any }) {
  return (
    <div className="card search-card">
      <div className="search-head"><Search size={17} /> 已准备检索</div>
      <div className="search-query">{c.query}</div>
      <a className="btn btn-ghost" href={c.url} target="_blank" rel="noreferrer">
        打开搜索结果 <ExternalLink size={14} />
      </a>
      <div className="sandbox-line">不编造实时答案；接入搜索 API 后可返回摘要。</div>
    </div>
  );
}

function TimerCard({ c }: { c: any }) {
  const end = useMemo(() => new Date(c.ends_at).getTime(), [c.ends_at]);
  const [left, setLeft] = useState(Math.max(0, end - Date.now()));
  useEffect(() => {
    const t = setInterval(() => setLeft(Math.max(0, end - Date.now())), 1000);
    return () => clearInterval(t);
  }, [end]);
  const mm = Math.floor(left / 60000);
  const ss = Math.floor((left % 60000) / 1000);
  return (
    <div className="card timer-card">
      <Timer size={22} />
      <div>
        <div className="timer-count">{String(mm).padStart(2, "0")}:{String(ss).padStart(2, "0")}</div>
        <div className="timer-label">{c.title} · {c.ends_at_text} 结束</div>
      </div>
    </div>
  );
}

function ScheduleCard({ c }: { c: any }) {
  return (
    <div className="card list-card">
      <div className="list-head"><Clock size={17} /> {c.date} 的日程</div>
      {(c.items || []).map((it: any, i: number) => (
        <div className="list-row" key={i}>
          <span className="list-time">{String(it.due_text || "").slice(-5)}</span>
          <span className="list-title">{it.title}</span>
          {it.source && <span className="badge">{it.source}</span>}
        </div>
      ))}
    </div>
  );
}

function AppCard({ c }: { c: any }) {
  return (
    <div className="card app-card">
      <div className="app-icon"><Sparkles size={18} /></div>
      <div>
        <div className="app-name">{c.title || c.app}</div>
        <div className="app-hint">{c.hint}</div>
      </div>
      {c.scheme ? <a className="btn btn-ghost" href={c.scheme}>打开 <ExternalLink size={13} /></a> : null}
    </div>
  );
}

function StatusCard({ c }: { c: any }) {
  return (
    <div className="card list-card">
      <div className="list-head"><Zap size={17} /> {c.title}</div>
      {(c.fields || []).map((f: any, i: number) => (
        <div className="field" key={i}>
          <span className="field-label">{f.label}</span>
          <span className="field-value">{f.value}</span>
        </div>
      ))}
    </div>
  );
}

function DatetimeCard({ c }: { c: any }) {
  return (
    <div className="card datetime-card">
      <div className="datetime-date">{c.date} <span>{c.weekday}</span></div>
      <div className="datetime-time">{c.time}</div>
    </div>
  );
}
