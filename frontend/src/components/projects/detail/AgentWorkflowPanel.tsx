/**
 * AgentWorkflowPanel — Live multi-agent workflow visualization
 * Animated pipeline: 5 persona agents connected by flowing data-packet connectors.
 * Connects to SSE stream; no external dependencies beyond what's already in the project.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Briefcase,
  Cpu,
  Target,
  FileText,
  ShieldCheck,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Activity,
  Coins,
  Hash,
  Layers,
  Bot,
} from "lucide-react";

// ─── Types ────────────────────────────────────────────────────────────

interface AgentEvent {
  type: "agent_event" | "complete" | "error" | "ping" | "token";
  agent?: string;
  agent_key?: string;
  icon?: string;
  color?: string;
  status?: "waiting" | "thinking" | "section_thinking" | "section_complete" | "complete" | "error";
  message?: string;
  output_preview?: string;
  timestamp?: string;
  judge?: JudgeResult;
  section?: string;
  section_step?: number;
  section_total?: number;
  running_tokens?: number;
  running_cost?: number;
  token?: string;
}

interface JudgeResult {
  score: number;
  completeness: number;
  accuracy: number;
  structure: number;
  relevance: number;
  strengths: string[];
  gaps: string[];
  recommendation: string;
}

interface AgentState {
  key: string;
  name: string;
  role: string;
  icon: React.ComponentType<{ className?: string }>;
  emoji?: string;     // dynamic-pipeline steps carry an emoji instead of a lucide icon
  color: string;
  status: "waiting" | "thinking" | "complete" | "error";
  message: string;
  outputPreview: string;
  judge?: JudgeResult;
  currentSection?: string;
  sectionsCompleted?: number;
  sectionsTotal?: number;
}

interface PipelineStepDef {
  name: string;
  icon?: string;
  role?: string;
}

interface AgentWorkflowPanelProps {
  projectId: string;
  analysisId: string;
  artifactName?: string;
  onComplete?: () => void;
  /** When set, the panel renders blocks matching the agent's configured pipeline. */
  pipelineShape?: string;
  customSteps?: PipelineStepDef[];
}

// ─── Agent definitions ────────────────────────────────────────────────

const AGENT_DEFS: AgentState[] = [
  { key: "business_analyst",   name: "Business Analyst",   role: "Business context",     icon: Briefcase,   color: "amber",  status: "waiting", message: "", outputPreview: "" },
  { key: "technical_architect",name: "Tech Architect",     role: "Architecture review",  icon: Cpu,         color: "cyan",   status: "waiting", message: "", outputPreview: "" },
  { key: "domain_specialist",  name: "Domain Specialist",  role: "Domain deep-dive",     icon: Target,      color: "violet", status: "waiting", message: "", outputPreview: "" },
  { key: "document_writer",    name: "Document Writer",    role: "Produces artifact",    icon: FileText,    color: "green",  status: "waiting", message: "", outputPreview: "" },
  { key: "llm_judge",          name: "LLM Judge",          role: "Quality evaluation",   icon: ShieldCheck, color: "red",    status: "waiting", message: "", outputPreview: "" },
];

const STEP_PALETTE = ["amber", "cyan", "violet", "red"];

const WRITER_DEF: AgentState = {
  key: "document_writer", name: "Document Writer", role: "Produces artifact",
  icon: FileText, color: "green", status: "waiting", message: "", outputPreview: "",
};

/**
 * Build the agent blocks to match a custom agent's configured pipeline. Falls
 * back to the 5-persona default (used by project deliverables) when no shape /
 * steps are supplied. Keys mirror the backend SSE `agent_key`s:
 *   dynamic → agent_1..agent_N + document_writer
 *   direct  → document_writer
 *   focused → domain_specialist + document_writer
 */
function buildAgentDefs(shape?: string, steps?: PipelineStepDef[]): { defs: AgentState[]; usedDefaults: boolean } {
  if (shape === "dynamic" && steps && steps.length) {
    const defs: AgentState[] = steps.map((s, i) => ({
      key: `agent_${i + 1}`,
      name: s.name || `Agent ${i + 1}`,
      role: s.role || "Custom step",
      icon: Bot,
      emoji: s.icon,
      color: STEP_PALETTE[i % STEP_PALETTE.length],
      status: "waiting", message: "", outputPreview: "",
    }));
    return { defs: [...defs, { ...WRITER_DEF }], usedDefaults: false };
  }
  if (shape === "direct") {
    return { defs: [{ ...WRITER_DEF }], usedDefaults: false };
  }
  if (shape === "focused") {
    return {
      defs: [
        { key: "domain_specialist", name: "Domain Specialist", role: "Domain deep-dive", icon: Target, color: "violet", status: "waiting", message: "", outputPreview: "" },
        { ...WRITER_DEF },
      ],
      usedDefaults: false,
    };
  }
  return { defs: AGENT_DEFS.map(a => ({ ...a })), usedDefaults: true };
}

// ─── Color maps ───────────────────────────────────────────────────────

const TEXT: Record<string, string> = {
  amber: "text-amber-400", cyan: "text-cyan-400",
  violet: "text-violet-400", green: "text-green-400", red: "text-red-400",
};
const BG: Record<string, string> = {
  amber: "bg-amber-400/10 border-amber-400/30",
  cyan:  "bg-cyan-400/10 border-cyan-400/30",
  violet:"bg-violet-400/10 border-violet-400/30",
  green: "bg-green-400/10 border-green-400/30",
  red:   "bg-red-400/10 border-red-400/30",
};
const PIPE_COLOR: Record<string, string> = {
  amber: "hsl(38 90% 55%)", cyan: "hsl(188 95% 50%)",
  violet: "hsl(258 80% 65%)", green: "hsl(160 85% 45%)", red: "hsl(0 72% 55%)",
};

// ─── Helpers ──────────────────────────────────────────────────────────

const formatTokens = (n: number) =>
  n >= 1_000_000 ? (n / 1_000_000).toFixed(1) + "M" : n >= 1_000 ? (n / 1_000).toFixed(1) + "K" : n.toString();

const formatCost = (c: number) => (c < 0.01 ? `$${c.toFixed(4)}` : `$${c.toFixed(3)}`);

// ─── Score ring ───────────────────────────────────────────────────────

const ScoreRing = ({ score }: { score: number }) => {
  const r = 28;
  const circ = 2 * Math.PI * r;
  const color = score >= 80 ? "#4ade80" : score >= 60 ? "#facc15" : "#f87171";
  return (
    <div className="relative w-16 h-16 flex items-center justify-center flex-shrink-0">
      <svg width="64" height="64" className="-rotate-90">
        <circle cx="32" cy="32" r={r} stroke="hsl(220 15% 25%)" strokeWidth="5" fill="none" />
        <circle cx="32" cy="32" r={r} stroke={color} strokeWidth="5" fill="none"
          strokeDasharray={`${(score / 100) * circ} ${circ}`} strokeLinecap="round" />
      </svg>
      <span className="absolute text-sm font-bold" style={{ color }}>{score}</span>
    </div>
  );
};

// ─── Brain activity dots ──────────────────────────────────────────────

const BrainDots = ({ color }: { color: string }) => (
  <div className="flex items-center gap-1 justify-center mt-2">
    {[0, 1, 2].map(i => (
      <span
        key={i}
        className="brain-dot w-1.5 h-1.5 rounded-full inline-block"
        style={{ backgroundColor: PIPE_COLOR[color], animationDelay: `${i * 0.18}s` }}
      />
    ))}
  </div>
);

// ─── Connector SVG ────────────────────────────────────────────────────
// Drawn between each pair of adjacent agent cards.
// state: "pending" | "active" | "done"

const Connector = ({
  fromColor,
  state,
}: {
  fromColor: string;
  state: "pending" | "active" | "done";
}) => {
  const color = PIPE_COLOR[fromColor];
  const W = 48;
  const H = 24;
  const mid = H / 2;

  return (
    <div className="flex-shrink-0 flex items-center" style={{ width: W }}>
      <svg width={W} height={H} overflow="visible">
        {/* Base pipe */}
        <line x1="0" y1={mid} x2={W} y2={mid} stroke="hsl(220 15% 22%)" strokeWidth="2" />

        {/* Overlay: active flow or dashed pending */}
        {state === "done" && (
          <line x1="0" y1={mid} x2={W} y2={mid}
            stroke={color} strokeWidth="2" opacity="0.7" />
        )}
        {state === "active" && (
          <line x1="0" y1={mid} x2={W} y2={mid}
            stroke={color} strokeWidth="2" opacity="0.8"
            className="pipe-active" />
        )}
        {state === "pending" && (
          <line x1="0" y1={mid} x2={W} y2={mid}
            stroke="hsl(220 15% 32%)" strokeWidth="1.5"
            className="pipe-pending" />
        )}

        {/* Arrowhead */}
        <polygon
          points={`${W - 6},${mid - 4} ${W},${mid} ${W - 6},${mid + 4}`}
          fill={state === "pending" ? "hsl(220 15% 32%)" : color}
          opacity={state === "pending" ? 0.4 : 0.9}
        />

        {/* Traveling packet dots — only when active */}
        {state === "active" && (
          <>
            <circle r="3.5" fill={color} opacity="0.9"
              style={{
                offsetPath: `path('M 0 ${mid} L ${W} ${mid}')`,
                offsetDistance: "0%",
                animation: "packet-travel 1.6s linear infinite",
              } as React.CSSProperties}
            />
            <circle r="2.5" fill={color} opacity="0.6"
              style={{
                offsetPath: `path('M 0 ${mid} L ${W} ${mid}')`,
                offsetDistance: "0%",
                animation: "packet-travel 1.6s linear infinite 0.55s",
              } as React.CSSProperties}
            />
          </>
        )}
      </svg>
    </div>
  );
};

// ─── Single agent card ────────────────────────────────────────────────

const AgentCard = ({
  agent,
  streamingBuffer,
}: {
  agent: AgentState;
  streamingBuffer?: string;
}) => {
  const Icon = agent.icon;
  const isActive = agent.status === "thinking";
  const isDone   = agent.status === "complete";
  const isError  = agent.status === "error";
  const isDocWriter = agent.key === "document_writer";
  const isJudge     = agent.key === "llm_judge";

  return (
    <div
      className={[
        "relative flex flex-col rounded-xl border p-3 transition-all duration-500 select-none",
        "min-w-0 flex-1",
        BG[agent.color],
        isActive  ? `border-2 agent-${agent.color} agent-glow-${agent.color}` : "",
        isDone    ? "agent-shimmer" : "",
      ].join(" ")}
      style={{ minWidth: 0 }}
    >
      {/* Top row: icon + status */}
      <div className="flex items-center justify-between mb-2">
        <div className={`w-8 h-8 rounded-lg flex items-center justify-center ${BG[agent.color]}`}>
          {isActive ? (
            <Loader2 className={`w-4 h-4 animate-spin ${TEXT[agent.color]}`} />
          ) : isDone ? (
            <CheckCircle2 className={`w-4 h-4 ${TEXT[agent.color]}`} />
          ) : isError ? (
            <AlertCircle className="w-4 h-4 text-destructive" />
          ) : agent.emoji ? (
            <span className="text-sm leading-none opacity-70">{agent.emoji}</span>
          ) : (
            <Icon className={`w-4 h-4 ${TEXT[agent.color]} opacity-50`} />
          )}
        </div>
        <span className={`text-[10px] font-semibold ${
          isActive ? TEXT[agent.color] : isDone ? "text-emerald-400" : "text-muted-foreground/40"
        }`}>
          {isActive ? "Active" : isDone ? "Done" : isError ? "Error" : "Waiting"}
        </span>
      </div>

      {/* Name + role */}
      <p className={`text-xs font-bold leading-tight line-clamp-2 ${isDone || isActive ? TEXT[agent.color] : "text-muted-foreground/50"}`}>
        {agent.name}
      </p>
      <p className="text-[10px] text-muted-foreground/50 mt-0.5 leading-tight line-clamp-2">{agent.role}</p>

      {/* Brain dots while thinking */}
      {isActive && !isDocWriter && !isJudge && <BrainDots color={agent.color} />}

      {/* Doc writer: section progress bar */}
      {isDocWriter && (agent.sectionsTotal ?? 0) > 0 && (
        <div className="mt-2">
          <div className="flex justify-between text-[10px] text-muted-foreground mb-0.5">
            <span>{agent.sectionsCompleted ?? 0}/{agent.sectionsTotal} sections</span>
            <span>{Math.round(((agent.sectionsCompleted ?? 0) / (agent.sectionsTotal ?? 1)) * 100)}%</span>
          </div>
          <Progress value={((agent.sectionsCompleted ?? 0) / (agent.sectionsTotal ?? 1)) * 100} className="h-1" />
          {streamingBuffer && isActive && (
            <div className="mt-1.5 text-[9px] font-mono text-green-300/70 leading-tight bg-black/30 rounded p-1 max-h-12 overflow-hidden">
              {streamingBuffer.slice(-180)}
              <span className="animate-pulse">▌</span>
            </div>
          )}
        </div>
      )}

      {/* Doc writer brain dots when no sections yet */}
      {isDocWriter && isActive && (agent.sectionsTotal ?? 0) === 0 && <BrainDots color={agent.color} />}

      {/* Judge: score ring when done */}
      {isJudge && agent.judge && (
        <div className="flex justify-center mt-2">
          <ScoreRing score={agent.judge.score} />
        </div>
      )}
      {isJudge && isActive && <BrainDots color={agent.color} />}

      {/* Active message for non-docwriter */}
      {!isDocWriter && !isJudge && agent.message && (isActive || isDone) && (
        <p className="text-[10px] text-foreground/60 mt-1.5 leading-tight line-clamp-2">{agent.message}</p>
      )}
    </div>
  );
};

// ─── Main component ───────────────────────────────────────────────────

export const AgentWorkflowPanel = ({
  projectId,
  analysisId,
  artifactName = "Deliverable",
  onComplete,
  pipelineShape,
  customSteps,
}: AgentWorkflowPanelProps) => {
  // Build the blocks once on mount to match the agent's configured pipeline
  const built = useMemo(() => buildAgentDefs(pipelineShape, customSteps), []); // eslint-disable-line react-hooks/exhaustive-deps
  const [agents, setAgents] = useState<AgentState[]>(built.defs);
  const [logs, setLogs] = useState<string[]>([]);
  const [isDone, setIsDone] = useState(false);
  const [judgeResult, setJudgeResult] = useState<JudgeResult | null>(null);
  const [sectionsCompleted, setSectionsCompleted] = useState(0);
  const [sectionsTotal, setSectionsTotal] = useState(0);
  const [currentSectionName, setCurrentSectionName] = useState("");
  const [runningTokens, setRunningTokens] = useState(0);
  const [runningCost, setRunningCost] = useState(0);
  const [streamingSection, setStreamingSection] = useState("");
  const [streamingBuffer, setStreamingBuffer] = useState("");

  const logRef = useRef<HTMLDivElement>(null);
  const esRef  = useRef<EventSource | null>(null);

  useEffect(() => {
    const es = new EventSource(`/api/projects/${projectId}/analyses/${analysisId}/stream`);
    esRef.current = es;
    es.onmessage = (e: MessageEvent) => {
      try { handleEvent(JSON.parse(e.data)); } catch { /* ignore */ }
    };
    es.onerror = () => { addLog("⚠ Connection lost."); es.close(); };
    return () => es.close();
  }, [analysisId]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logs]);

  const handleEvent = (event: AgentEvent) => {
    if (event.type === "ping") return;

    if (event.type === "token") {
      if (event.section && event.section !== streamingSection) {
        setStreamingSection(event.section);
        setStreamingBuffer("");
      }
      if (event.token) {
        setStreamingBuffer(prev => {
          const next = prev + event.token;
          return next.length > 400 ? next.slice(-400) : next;
        });
      }
      return;
    }

    if (event.running_tokens !== undefined) setRunningTokens(event.running_tokens);
    if (event.running_cost   !== undefined) setRunningCost(event.running_cost);

    if (event.type === "complete") {
      setIsDone(true);
      setStreamingBuffer("");
      addLog("✅ All agents completed successfully.");
      onComplete?.();
      esRef.current?.close();
      return;
    }
    if (event.type === "error") {
      addLog(`❌ Error: ${event.message || "Unknown error"}`);
      setIsDone(true);
      esRef.current?.close();
      return;
    }

    const agentKey = event.agent_key;
    if (!agentKey) return;

    if (event.status === "section_thinking") {
      if (event.section_total !== undefined) setSectionsTotal(event.section_total);
      setCurrentSectionName(event.section || "");
      addLog(`  [Document Writer] ✍ Writing: ${event.section}…`);
      setAgents(prev => prev.map(a =>
        a.key === "document_writer"
          ? { ...a, status: "thinking", message: `Writing: ${event.section}…`,
              currentSection: event.section, sectionsCompleted: event.section_step, sectionsTotal: event.section_total }
          : a
      ));
      return;
    }
    if (event.status === "section_complete") {
      if (event.section_step  !== undefined) setSectionsCompleted(event.section_step);
      if (event.section_total !== undefined) setSectionsTotal(event.section_total);
      setCurrentSectionName("");
      addLog(`  [Document Writer] ✓ ${event.section} (${event.section_step}/${event.section_total})`);
      setAgents(prev => prev.map(a =>
        a.key === "document_writer"
          ? { ...a, message: event.message || a.message,
              sectionsCompleted: event.section_step, sectionsTotal: event.section_total }
          : a
      ));
      return;
    }

    const icon = event.status === "thinking" ? "⚡" : event.status === "complete" ? "✓" : "●";
    addLog(`[${event.agent}] ${icon} ${event.message || ""}`);

    setAgents(prev => prev.map(a => {
      if (a.key !== agentKey) return a;
      const updated: AgentState = {
        ...a,
        status: (["complete","thinking","error"].includes(event.status ?? "")) ? event.status as AgentState["status"] : a.status,
        message: event.message || a.message,
        outputPreview: event.output_preview || a.outputPreview,
      };
      if (event.judge) { updated.judge = event.judge; setJudgeResult(event.judge); }
      if (event.section_total !== undefined) updated.sectionsTotal = event.section_total;
      return updated;
    }));
  };

  const addLog = (msg: string) => {
    const ts = new Date().toLocaleTimeString();
    setLogs(prev => [...prev.slice(-200), `${ts}  ${msg}`]);
  };

  // Progress computation — fixed weights for the default 5-persona pipeline,
  // otherwise distribute across the configured blocks (writer weighted heavier).
  const weights = useMemo<Record<string, number>>(() => {
    if (built.usedDefaults) {
      return { business_analyst: 12, technical_architect: 12, domain_specialist: 12, document_writer: 49, llm_judge: 15 };
    }
    const hasWriter = built.defs.some(a => a.key === "document_writer");
    const writerW = hasWriter ? 45 : 0;
    const others = built.defs.filter(a => a.key !== "document_writer");
    const each = others.length ? (100 - writerW) / others.length : 100;
    const w: Record<string, number> = {};
    built.defs.forEach(a => { w[a.key] = a.key === "document_writer" ? writerW : each; });
    return w;
  }, [built]);

  const overallProgress = Math.min(100, Math.round(
    agents.reduce((acc, a) => {
      const w = weights[a.key] ?? 0;
      if (a.status === "complete") return acc + w;
      if (a.key === "document_writer" && sectionsTotal > 0)
        return acc + (sectionsCompleted / sectionsTotal) * w;
      return acc;
    }, 0)
  ));

  const completedCount = agents.filter(a => a.status === "complete").length;

  // Connector state between agent[i] and agent[i+1]
  const connectorState = (idx: number): "done" | "active" | "pending" => {
    const left  = agents[idx];
    const right = agents[idx + 1];
    if (!right) return "pending";
    if (left.status === "complete" && right.status === "complete") return "done";
    if (left.status === "complete" && right.status === "thinking")  return "active";
    if (left.status === "thinking")  return "active";
    return "pending";
  };

  return (
    <div className="space-y-4 min-w-0">
      {/* ── Header ── */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Activity className="w-5 h-5 text-primary animate-pulse" />
          <h3 className="font-semibold">
            Agent Workflow — <span className="text-primary">{artifactName}</span>
          </h3>
        </div>
        {isDone ? (
          <Badge className="bg-success/10 text-success border-success/30">Complete</Badge>
        ) : (
          <Badge className="bg-primary/10 text-primary border-primary/30">
            <Loader2 className="w-3 h-3 mr-1 animate-spin" />Running
          </Badge>
        )}
      </div>

      {/* ── Live stats ── */}
      <div className="grid grid-cols-3 gap-3">
        <div className="flex items-center gap-2 p-2.5 rounded-lg bg-muted/40 border border-border">
          <Layers className="w-4 h-4 text-primary flex-shrink-0" />
          <div className="min-w-0">
            <p className="text-[10px] text-muted-foreground leading-none mb-0.5">Sections</p>
            <p className="text-sm font-mono font-bold leading-none">
              {sectionsTotal > 0 ? `${sectionsCompleted}/${sectionsTotal}` : `${completedCount}/${agents.length} agents`}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 p-2.5 rounded-lg bg-muted/40 border border-border">
          <Hash className="w-4 h-4 text-violet-400 flex-shrink-0" />
          <div className="min-w-0">
            <p className="text-[10px] text-muted-foreground leading-none mb-0.5">Tokens</p>
            <p className="text-sm font-mono font-bold leading-none text-violet-400">
              {runningTokens > 0 ? formatTokens(runningTokens) : "—"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 p-2.5 rounded-lg bg-muted/40 border border-border">
          <Coins className="w-4 h-4 text-amber-400 flex-shrink-0" />
          <div className="min-w-0">
            <p className="text-[10px] text-muted-foreground leading-none mb-0.5">Cost</p>
            <p className="text-sm font-mono font-bold leading-none text-amber-400">
              {runningCost > 0 ? formatCost(runningCost) : "—"}
            </p>
          </div>
        </div>
      </div>

      {/* ── Overall progress bar ── */}
      <div className="space-y-1">
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            {sectionsTotal > 0 ? `${sectionsCompleted} of ${sectionsTotal} sections` : `${completedCount} of ${agents.length} agents`}
            {currentSectionName && !isDone && (
              <span className="ml-2 text-primary animate-pulse">· {currentSectionName}…</span>
            )}
          </span>
          <span className="font-mono">{overallProgress}%</span>
        </div>
        <Progress value={overallProgress} className="h-2" />
      </div>

      {/* ── Animated pipeline ── */}
      <div className="flex items-stretch gap-0 w-full min-w-0 overflow-x-auto pb-1">
        {agents.map((agent, idx) => (
          <div key={agent.key} className="flex items-center" style={{ flex: agent.key === "document_writer" ? "1 0 210px" : "1 0 185px" }}>
            <AgentCard
              agent={agent}
              streamingBuffer={agent.key === "document_writer" ? streamingBuffer : undefined}
            />
            {idx < agents.length - 1 && (
              <Connector fromColor={agent.color} state={connectorState(idx)} />
            )}
          </div>
        ))}
      </div>

      {/* ── Judge results panel ── */}
      {judgeResult && (
        <Card className="p-4 border border-red-400/20 bg-red-400/5">
          <div className="flex items-start gap-4">
            <ScoreRing score={judgeResult.score} />
            <div className="flex-1">
              <div className="flex items-center gap-2 mb-2">
                <ShieldCheck className="w-4 h-4 text-red-400" />
                <h4 className="font-semibold text-sm">LLM Judge Evaluation</h4>
                <Badge variant="outline" className="text-xs">
                  {judgeResult.score >= 80 ? "High Quality" : judgeResult.score >= 60 ? "Acceptable" : "Needs Review"}
                </Badge>
              </div>
              <div className="grid grid-cols-4 gap-2 mb-3">
                {[
                  { label: "Completeness", value: judgeResult.completeness, max: 25 },
                  { label: "Accuracy",     value: judgeResult.accuracy,     max: 25 },
                  { label: "Structure",    value: judgeResult.structure,     max: 25 },
                  { label: "Relevance",    value: judgeResult.relevance,     max: 25 },
                ].map(({ label, value, max }) => (
                  <div key={label}>
                    <div className="flex justify-between text-xs mb-1">
                      <span className="text-muted-foreground">{label}</span>
                      <span className="font-medium">{value}/{max}</span>
                    </div>
                    <Progress value={(value / max) * 100} className="h-1" />
                  </div>
                ))}
              </div>
              <div className="grid grid-cols-2 gap-3 text-xs">
                {judgeResult.strengths.length > 0 && (
                  <div>
                    <p className="text-emerald-400 font-medium mb-1">✓ Strengths</p>
                    <ul className="space-y-0.5">
                      {judgeResult.strengths.slice(0, 3).map((s, i) => (
                        <li key={i} className="text-muted-foreground">• {s}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {judgeResult.gaps.length > 0 && (
                  <div>
                    <p className="text-amber-400 font-medium mb-1">⚠ Gaps</p>
                    <ul className="space-y-0.5">
                      {judgeResult.gaps.slice(0, 3).map((g, i) => (
                        <li key={i} className="text-muted-foreground">• {g}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          </div>
        </Card>
      )}

      {/* ── Live activity log ── */}
      <div>
        <p className="text-xs text-muted-foreground mb-1 flex items-center gap-1">
          <Activity className="w-3 h-3" />Live Activity Log
        </p>
        <div
          ref={logRef}
          className="live-log bg-card border border-border rounded-lg p-3 h-32 overflow-y-auto scrollbar-thin"
        >
          {logs.length === 0 ? (
            <p className="text-muted-foreground text-xs">Connecting to agent stream…</p>
          ) : (
            logs.map((log, i) => (
              <div key={i} className="text-muted-foreground text-xs leading-relaxed">{log}</div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
