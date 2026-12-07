import {
  Bell, ClipboardCheck, Download, HeartHandshake, MessageSquare, Plus, ReceiptText, Settings, Users,
} from "lucide-react";
import type { Health } from "./types";

const NAV = [
  { key: "chat", label: "对话", icon: MessageSquare },
  { key: "companion", label: "陪伴", icon: HeartHandshake },
  { key: "orders", label: "订单", icon: ReceiptText },
  { key: "reminders", label: "提醒", icon: Bell },
  { key: "contacts", label: "联系人", icon: Users },
  { key: "evaluation", label: "评测", icon: ClipboardCheck },
  { key: "settings", label: "设置", icon: Settings },
];

interface Props {
  active: string;
  onChange: (key: string) => void;
  health: Health | null;
  canInstall: boolean;
  onInstall: () => void;
  onNew: () => void;
  simpleMode?: boolean;
  demoMode?: boolean;
}

export function Sidebar({ active, onChange, health, canInstall, onInstall, onNew, simpleMode = false, demoMode = false }: Props) {
  const nav = NAV.filter((item) => {
    if (item.key === "evaluation") return demoMode;
    if (simpleMode) return ["chat", "companion", "reminders", "settings"].includes(item.key);
    return true;
  });
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-mark">悦</span>
        <div>
          <div className="brand-name">悦龄</div>
          <div className="brand-sub">适老智能生活助手</div>
        </div>
      </div>

      <button type="button" className="new-chat" onClick={onNew}>
        <Plus size={16} /> 新对话
      </button>

      <nav className="nav">
        {nav.map(({ key, label, icon: Icon }) => (
          <button
            type="button"
            key={key}
            className={`nav-item ${active === key ? "active" : ""}`}
            onClick={() => onChange(key)}
          >
            <Icon size={18} />
            <span>{label}</span>
            {key === "orders" && health?.stats?.orders ? (
              <span className="nav-count">{health.stats.orders}</span>
            ) : null}
            {key === "reminders" && health?.stats?.reminders ? (
              <span className="nav-count">{health.stats.reminders}</span>
            ) : null}
          </button>
        ))}
      </nav>

      <div className="sidebar-spacer" />

      {canInstall && (
        <button type="button" className="install-card" onClick={onInstall}>
          <span className="install-icon"><Download size={17} /></span>
          <span>
            <strong>安装到手机</strong>
            <small>像原生 App 一样使用</small>
          </span>
        </button>
      )}

      <div className="side-status">
        <div className="side-status-row">
          <span className={`live-dot ${health ? "on" : ""}`} />
          <span>{health ? "服务已连接" : "正在连接服务"}</span>
          <span className="version">v{health?.version || "2.0"}</span>
        </div>
        <div className="side-status-sub">
          {demoMode
            ? (health?.llm?.active ? `模型辅助 · ${health.llm.model}` : "本地规则运行")
            : (health ? "现在可以使用" : "请稍候")}
        </div>
      </div>
    </aside>
  );
}

export function MobileNav({ active, onChange, simpleMode = false, demoMode = false }: {
  active: string; onChange: (key: string) => void; simpleMode?: boolean; demoMode?: boolean;
}) {
  const nav = NAV.filter((item) => {
    if (item.key === "evaluation") return demoMode;
    if (simpleMode) return ["chat", "companion", "reminders", "settings"].includes(item.key);
    return true;
  });
  return (
    <nav className={`mobile-nav ${simpleMode ? "simple" : ""} ${demoMode ? "demo" : ""}`}>
      {nav.map(({ key, label, icon: Icon }) => (
        <button
          type="button"
          key={key}
          className={`mobile-nav-item ${active === key ? "active" : ""}`}
          onClick={() => onChange(key)}
        >
          <Icon size={20} />
          <span>{label}</span>
        </button>
      ))}
    </nav>
  );
}
