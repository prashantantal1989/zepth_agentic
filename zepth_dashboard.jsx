import { useState } from "react";

const AGENTS = [
  {
    id: "doc_register",
    name: "Document Register",
    icon: "📄",
    color: "#2563EB",
    kpis: [
      { label: "Pending Review", value: 23, prev: 18, unit: "" },
      { label: "Overdue Reviews", value: 7, prev: 9, unit: "" },
      { label: "Uploaded (24h)", value: 34, prev: 28, unit: "" },
    ],
    insight: "Project Horizon has 14 unacknowledged structural drawings older than 7 days — 3 are revision-critical.",
    risks: [
      { severity: "high", type: "document_delay", project: "Horizon Tower", summary: "14 structural drawings unacknowledged >7 days", action: "Escalate to design lead" },
      { severity: "medium", type: "version_conflict", project: "Metro Plaza", summary: "Superseded drawings still referenced in active RFIs", action: "Audit document references" },
    ],
  },
  {
    id: "rfi",
    name: "RFI",
    icon: "❓",
    color: "#7C3AED",
    kpis: [
      { label: "Open RFIs", value: 42, prev: 38, unit: "" },
      { label: "Overdue", value: 11, prev: 14, unit: "" },
      { label: "Avg Response", value: 4.2, prev: 5.1, unit: "days" },
    ],
    insight: "Contractor Apex has 6 overdue RFIs — longest pending 22 days. MEP coordination at risk on Tower B.",
    risks: [
      { severity: "high", type: "rfi_bottleneck", project: "Tower B", summary: "6 overdue RFIs from Apex, longest 22 days", action: "Contact contractor PM" },
    ],
  },
  {
    id: "submittal",
    name: "Submittal",
    icon: "📋",
    color: "#059669",
    kpis: [
      { label: "Open Submittals", value: 67, prev: 71, unit: "" },
      { label: "Rejection Rate", value: 38, prev: 22, unit: "%" },
      { label: "Near Deadline", value: 9, prev: 5, unit: "" },
    ],
    insight: "MEP submittals have a 40% rejection rate this month — double the portfolio average. Spec clarity issue suspected.",
    risks: [
      { severity: "high", type: "submittal_delay", project: "Multiple", summary: "40% MEP rejection rate causing resubmission cycles", action: "Review MEP spec sections with design team" },
      { severity: "medium", type: "deadline_risk", project: "Greenfield", summary: "9 submittals within 5 days of deadline", action: "Prioritize reviewer assignments" },
    ],
  },
  {
    id: "transmittal",
    name: "Transmittal",
    icon: "📨",
    color: "#D97706",
    kpis: [
      { label: "Pending Ack", value: 15, prev: 12, unit: "" },
      { label: "Sent/Received (24h)", value: 28, prev: 31, unit: "" },
      { label: "Avg Ack Time", value: 3.1, prev: 2.8, unit: "days" },
    ],
    insight: "Design consultant hasn't acknowledged 3 transmittals sent over 10 days ago on Tower B.",
    risks: [
      { severity: "medium", type: "transmittal_gap", project: "Tower B", summary: "3 transmittals unacknowledged >10 days from design consultant", action: "Follow up with design firm" },
    ],
  },
  {
    id: "authority",
    name: "Authority Approval",
    icon: "🏛️",
    color: "#DC2626",
    kpis: [
      { label: "Expiring <30d", value: 4, prev: 2, unit: "" },
      { label: "Blocked Projects", value: 2, prev: 2, unit: "" },
      { label: "Avg Cycle Time", value: 45, prev: 42, unit: "days" },
    ],
    insight: "Fire NOC for Tower B expires in 18 days — renewal application not yet submitted. Critical path risk.",
    risks: [
      { severity: "high", type: "regulatory_risk", project: "Tower B", summary: "Fire NOC expires in 18 days, no renewal filed", action: "Immediate renewal application" },
      { severity: "high", type: "regulatory_risk", project: "Greenfield", summary: "Environmental clearance blocked — missing documentation", action: "Compile and submit docs this week" },
      { severity: "medium", type: "expiry_warning", project: "Metro Plaza", summary: "Structural approval expires in 28 days", action: "Initiate renewal process" },
    ],
  },
  {
    id: "mail",
    name: "Mail Intelligence",
    icon: "✉️",
    color: "#0891B2",
    kpis: [
      { label: "Unanswered >5d", value: 18, prev: 14, unit: "" },
      { label: "Volume (24h)", value: 73, prev: 65, unit: "" },
      { label: "Avg Response", value: 2.8, prev: 3.2, unit: "days" },
    ],
    insight: "12 unanswered letters from the client on Project Greenfield — oldest is 15 days. Potential escalation risk.",
    risks: [
      { severity: "medium", type: "communication_gap", project: "Greenfield", summary: "12 unanswered client letters, oldest 15 days", action: "Draft responses and assign to project team" },
    ],
  },
];

const ALL_RISKS = AGENTS.flatMap((a) =>
  a.risks.map((r) => ({ ...r, source: a.name, sourceColor: a.color, sourceIcon: a.icon }))
).sort((a, b) => {
  const order = { high: 0, medium: 1, low: 2 };
  return order[a.severity] - order[b.severity];
});

const RISK_COUNTS = {
  high: ALL_RISKS.filter((r) => r.severity === "high").length,
  medium: ALL_RISKS.filter((r) => r.severity === "medium").length,
  low: ALL_RISKS.filter((r) => r.severity === "low").length,
};

function TrendArrow({ current, previous }) {
  if (current === previous) return <span style={{ color: "#94A3B8", fontSize: 12 }}>—</span>;
  const up = current > previous;
  return (
    <span style={{ color: up ? "#EF4444" : "#22C55E", fontSize: 12, fontWeight: 600 }}>
      {up ? "▲" : "▼"} {Math.abs(current - previous)}
    </span>
  );
}

function AgentCard({ agent, onAsk }) {
  return (
    <div
      style={{
        background: "#FFFFFF",
        borderRadius: 10,
        border: "1px solid #E2E8F0",
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
        transition: "box-shadow 0.2s",
      }}
      onMouseEnter={(e) => (e.currentTarget.style.boxShadow = "0 4px 24px rgba(0,0,0,0.08)")}
      onMouseLeave={(e) => (e.currentTarget.style.boxShadow = "none")}
    >
      <div style={{ padding: "14px 16px 10px", borderBottom: "1px solid #F1F5F9", display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ fontSize: 18 }}>{agent.icon}</span>
        <span style={{ fontWeight: 700, fontSize: 14, color: "#1E293B", letterSpacing: "-0.01em" }}>{agent.name}</span>
        <div
          style={{
            marginLeft: "auto",
            width: 7,
            height: 7,
            borderRadius: "50%",
            background: "#22C55E",
            boxShadow: "0 0 4px rgba(34,197,94,0.4)",
          }}
        />
      </div>
      <div style={{ padding: "12px 16px", display: "flex", gap: 6, flex: 1, flexDirection: "column" }}>
        {agent.kpis.map((kpi, i) => (
          <div key={i} style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", padding: "4px 0" }}>
            <span style={{ fontSize: 12, color: "#64748B", fontWeight: 500 }}>{kpi.label}</span>
            <div style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
              <span style={{ fontSize: 20, fontWeight: 800, color: "#0F172A", letterSpacing: "-0.02em" }}>
                {kpi.value}{kpi.unit && <span style={{ fontSize: 11, fontWeight: 500, color: "#94A3B8", marginLeft: 2 }}>{kpi.unit}</span>}
              </span>
              <TrendArrow current={kpi.value} previous={kpi.prev} />
            </div>
          </div>
        ))}
      </div>
      <div
        style={{
          margin: "0 12px",
          padding: "10px 12px",
          background: `${agent.color}08`,
          borderRadius: 8,
          borderLeft: `3px solid ${agent.color}`,
        }}
      >
        <div style={{ fontSize: 10, fontWeight: 700, color: agent.color, textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 3 }}>
          AI Insight
        </div>
        <div style={{ fontSize: 11.5, color: "#334155", lineHeight: 1.45 }}>{agent.insight}</div>
      </div>
      <div style={{ padding: "10px 12px 12px" }}>
        <button
          onClick={() => onAsk(agent)}
          style={{
            width: "100%",
            padding: "8px 0",
            background: "transparent",
            border: `1.5px solid ${agent.color}30`,
            borderRadius: 7,
            color: agent.color,
            fontSize: 12,
            fontWeight: 700,
            cursor: "pointer",
            transition: "all 0.15s",
            letterSpacing: "0.01em",
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = agent.color;
            e.currentTarget.style.color = "#FFF";
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = "transparent";
            e.currentTarget.style.color = agent.color;
          }}
        >
          Ask Agent →
        </button>
      </div>
    </div>
  );
}

function RiskBanner({ onExpand, expanded }) {
  const topRisk = ALL_RISKS[0];
  return (
    <div
      style={{
        background: "linear-gradient(135deg, #1E293B 0%, #0F172A 100%)",
        borderRadius: 10,
        padding: "14px 20px",
        display: "flex",
        alignItems: "center",
        gap: 16,
        cursor: "pointer",
        transition: "all 0.2s",
      }}
      onClick={onExpand}
      onMouseEnter={(e) => (e.currentTarget.style.transform = "translateY(-1px)")}
      onMouseLeave={(e) => (e.currentTarget.style.transform = "none")}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 16, fontWeight: 800, color: "#FFF" }}>
        <span>⚠️</span> Risk Overview
      </div>
      <div style={{ display: "flex", gap: 8 }}>
        {[
          { label: "HIGH", count: RISK_COUNTS.high, bg: "#DC2626" },
          { label: "MED", count: RISK_COUNTS.medium, bg: "#D97706" },
          { label: "LOW", count: RISK_COUNTS.low, bg: "#22C55E" },
        ].map((r) => (
          <div
            key={r.label}
            style={{
              background: `${r.bg}25`,
              border: `1px solid ${r.bg}50`,
              borderRadius: 6,
              padding: "3px 10px",
              display: "flex",
              alignItems: "center",
              gap: 5,
            }}
          >
            <span style={{ fontSize: 16, fontWeight: 800, color: r.bg }}>{r.count}</span>
            <span style={{ fontSize: 10, fontWeight: 600, color: `${r.bg}CC`, letterSpacing: "0.05em" }}>{r.label}</span>
          </div>
        ))}
      </div>
      <div style={{ flex: 1, fontSize: 12, color: "#94A3B8", marginLeft: 8, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
        Top: {topRisk.summary} — {topRisk.project}
      </div>
      <div style={{ color: "#64748B", fontSize: 12, fontWeight: 600, flexShrink: 0 }}>
        {expanded ? "Collapse ▲" : "View Register ▼"}
      </div>
    </div>
  );
}

function RiskRegister() {
  return (
    <div
      style={{
        background: "#FFFFFF",
        borderRadius: 10,
        border: "1px solid #E2E8F0",
        overflow: "hidden",
        animation: "slideDown 0.3s ease",
      }}
    >
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
        <thead>
          <tr style={{ background: "#F8FAFC", borderBottom: "2px solid #E2E8F0" }}>
            {["Severity", "Source Agent", "Type", "Project", "Summary", "Action"].map((h) => (
              <th
                key={h}
                style={{
                  padding: "10px 12px",
                  textAlign: "left",
                  fontWeight: 700,
                  color: "#475569",
                  fontSize: 11,
                  textTransform: "uppercase",
                  letterSpacing: "0.04em",
                }}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ALL_RISKS.map((risk, i) => (
            <tr
              key={i}
              style={{
                borderBottom: "1px solid #F1F5F9",
                transition: "background 0.1s",
              }}
              onMouseEnter={(e) => (e.currentTarget.style.background = "#F8FAFC")}
              onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
            >
              <td style={{ padding: "10px 12px" }}>
                <span
                  style={{
                    padding: "3px 8px",
                    borderRadius: 4,
                    fontSize: 10,
                    fontWeight: 800,
                    textTransform: "uppercase",
                    letterSpacing: "0.05em",
                    background: risk.severity === "high" ? "#FEE2E2" : risk.severity === "medium" ? "#FEF3C7" : "#DCFCE7",
                    color: risk.severity === "high" ? "#DC2626" : risk.severity === "medium" ? "#D97706" : "#16A34A",
                  }}
                >
                  {risk.severity}
                </span>
              </td>
              <td style={{ padding: "10px 12px" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <span>{risk.sourceIcon}</span>
                  <span style={{ fontWeight: 600, color: "#334155" }}>{risk.source}</span>
                </div>
              </td>
              <td style={{ padding: "10px 12px", color: "#64748B" }}>{risk.type}</td>
              <td style={{ padding: "10px 12px", fontWeight: 600, color: "#334155" }}>{risk.project}</td>
              <td style={{ padding: "10px 12px", color: "#475569", maxWidth: 220 }}>{risk.summary}</td>
              <td style={{ padding: "10px 12px", color: risk.sourceColor, fontWeight: 600, fontSize: 11 }}>{risk.action}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ChatPanel({ agent, onClose }) {
  const [messages, setMessages] = useState([
    { role: "assistant", text: `Hello! I'm the ${agent.name} Agent. I have access to all ${agent.name.toLowerCase()} data across your portfolio. What would you like to know?` },
  ]);
  const [input, setInput] = useState("");

  const handleSend = () => {
    if (!input.trim()) return;
    const userMsg = input.trim();
    setMessages((m) => [...m, { role: "user", text: userMsg }]);
    setInput("");
    setTimeout(() => {
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: `Based on the current ${agent.name.toLowerCase()} data, here's what I found:\n\n${agent.insight}\n\nWould you like me to drill deeper into any specific project or metric?`,
        },
      ]);
    }, 800);
  };

  return (
    <div
      style={{
        position: "fixed",
        top: 0,
        right: 0,
        width: 380,
        height: "100vh",
        background: "#FFF",
        borderLeft: "1px solid #E2E8F0",
        boxShadow: "-8px 0 30px rgba(0,0,0,0.08)",
        display: "flex",
        flexDirection: "column",
        zIndex: 1000,
        animation: "slideIn 0.25s ease",
      }}
    >
      <div
        style={{
          padding: "16px 20px",
          borderBottom: "1px solid #E2E8F0",
          display: "flex",
          alignItems: "center",
          gap: 10,
          background: `${agent.color}08`,
        }}
      >
        <span style={{ fontSize: 20 }}>{agent.icon}</span>
        <div>
          <div style={{ fontWeight: 700, fontSize: 14, color: "#1E293B" }}>{agent.name} Agent</div>
          <div style={{ fontSize: 11, color: "#64748B" }}>Q&A Mode — Portfolio Scope</div>
        </div>
        <button
          onClick={onClose}
          style={{
            marginLeft: "auto",
            background: "none",
            border: "none",
            fontSize: 20,
            color: "#94A3B8",
            cursor: "pointer",
            padding: 4,
          }}
        >
          ✕
        </button>
      </div>
      <div style={{ flex: 1, overflow: "auto", padding: "16px 20px", display: "flex", flexDirection: "column", gap: 12 }}>
        {messages.map((msg, i) => (
          <div
            key={i}
            style={{
              alignSelf: msg.role === "user" ? "flex-end" : "flex-start",
              background: msg.role === "user" ? agent.color : "#F1F5F9",
              color: msg.role === "user" ? "#FFF" : "#334155",
              padding: "10px 14px",
              borderRadius: msg.role === "user" ? "12px 12px 2px 12px" : "12px 12px 12px 2px",
              maxWidth: "85%",
              fontSize: 13,
              lineHeight: 1.5,
              whiteSpace: "pre-line",
            }}
          >
            {msg.text}
          </div>
        ))}
      </div>
      <div style={{ padding: "12px 16px", borderTop: "1px solid #E2E8F0", display: "flex", gap: 8 }}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSend()}
          placeholder={`Ask about ${agent.name.toLowerCase()}...`}
          style={{
            flex: 1,
            padding: "10px 14px",
            border: "1.5px solid #E2E8F0",
            borderRadius: 8,
            fontSize: 13,
            outline: "none",
            transition: "border-color 0.15s",
          }}
          onFocus={(e) => (e.target.style.borderColor = agent.color)}
          onBlur={(e) => (e.target.style.borderColor = "#E2E8F0")}
        />
        <button
          onClick={handleSend}
          style={{
            padding: "10px 16px",
            background: agent.color,
            color: "#FFF",
            border: "none",
            borderRadius: 8,
            fontWeight: 700,
            fontSize: 13,
            cursor: "pointer",
          }}
        >
          Send
        </button>
      </div>
    </div>
  );
}

export default function ZepthDashboard() {
  const [riskExpanded, setRiskExpanded] = useState(false);
  const [chatAgent, setChatAgent] = useState(null);
  const [selectedProject, setSelectedProject] = useState("all");

  return (
    <div style={{ minHeight: "100vh", background: "#F1F5F9", fontFamily: "'DM Sans', 'Segoe UI', system-ui, sans-serif" }}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');
        @keyframes slideIn { from { transform: translateX(100%); } to { transform: translateX(0); } }
        @keyframes slideDown { from { opacity: 0; max-height: 0; } to { opacity: 1; max-height: 600px; } }
        * { box-sizing: border-box; margin: 0; padding: 0; }
      `}</style>

      {/* Header */}
      <div
        style={{
          background: "#FFFFFF",
          borderBottom: "1px solid #E2E8F0",
          padding: "12px 28px",
          display: "flex",
          alignItems: "center",
          gap: 16,
          position: "sticky",
          top: 0,
          zIndex: 100,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div
            style={{
              width: 30,
              height: 30,
              borderRadius: 8,
              background: `linear-gradient(135deg, ${AGENTS[0].color}, ${AGENTS[1].color})`,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "#FFF",
              fontWeight: 800,
              fontSize: 14,
            }}
          >
            Z
          </div>
          <span style={{ fontWeight: 800, fontSize: 16, color: "#0F172A", letterSpacing: "-0.02em" }}>Zepth AI</span>
          <span style={{ fontSize: 10, fontWeight: 600, color: "#94A3B8", background: "#F1F5F9", padding: "2px 8px", borderRadius: 4, marginLeft: 2 }}>
            AGENT NETWORK
          </span>
        </div>

        <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 12 }}>
          <select
            value={selectedProject}
            onChange={(e) => setSelectedProject(e.target.value)}
            style={{
              padding: "7px 28px 7px 12px",
              border: "1.5px solid #E2E8F0",
              borderRadius: 7,
              fontSize: 12,
              fontWeight: 600,
              color: "#334155",
              background: "#FFF",
              cursor: "pointer",
              outline: "none",
              appearance: "none",
              backgroundImage: `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M0 0l5 6 5-6z' fill='%2394A3B8'/%3E%3C/svg%3E")`,
              backgroundRepeat: "no-repeat",
              backgroundPosition: "right 10px center",
            }}
          >
            <option value="all">All Projects (Portfolio)</option>
            <option value="tower-b">Tower B</option>
            <option value="horizon">Horizon Tower</option>
            <option value="greenfield">Greenfield</option>
            <option value="metro">Metro Plaza</option>
          </select>
          <div style={{ fontSize: 11, color: "#94A3B8", fontWeight: 500 }}>
            Last updated: <span style={{ fontWeight: 700, color: "#64748B" }}>Today, 06:00 AM</span>
          </div>
          <button
            style={{
              padding: "7px 14px",
              background: "#0F172A",
              color: "#FFF",
              border: "none",
              borderRadius: 7,
              fontSize: 11,
              fontWeight: 700,
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: 5,
            }}
          >
            ↻ Refresh
          </button>
        </div>
      </div>

      {/* Main Content */}
      <div style={{ padding: "20px 28px", maxWidth: 1280, margin: "0 auto" }}>
        {/* Risk Banner */}
        <RiskBanner expanded={riskExpanded} onExpand={() => setRiskExpanded(!riskExpanded)} />

        {/* Risk Register (expandable) */}
        {riskExpanded && (
          <div style={{ marginTop: 12 }}>
            <RiskRegister />
          </div>
        )}

        {/* Agent Grid */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(3, 1fr)",
            gap: 16,
            marginTop: 20,
          }}
        >
          {AGENTS.map((agent) => (
            <AgentCard key={agent.id} agent={agent} onAsk={setChatAgent} />
          ))}
        </div>

        {/* Footer */}
        <div style={{ textAlign: "center", padding: "24px 0 12px", fontSize: 11, color: "#94A3B8" }}>
          Powered by LangGraph + GPT-4 — 7 Agents · 3 Graphs · Real-time Construction Intelligence
        </div>
      </div>

      {/* Chat Panel */}
      {chatAgent && <ChatPanel agent={chatAgent} onClose={() => setChatAgent(null)} />}
    </div>
  );
}
