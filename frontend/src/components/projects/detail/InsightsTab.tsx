import { useState, useEffect, useRef, useCallback } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  TrendingUp,
  AlertCircle,
  Lightbulb,
  Database,
  Code,
  Cloud,
  Loader2,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Network,
  Cpu,
  GitBranch,
  Layers,
  Activity,
  Link2,
  Terminal,
  ChevronDown,
  ChevronUp,
  Info,
} from "lucide-react";
import {
  api,
  Insights,
  KnowledgeGraphNode,
  KnowledgeGraphEdge,
  KnowledgeGraphGroup,
  TechStackData,
  TechLanguage,
} from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

interface InsightsTabProps {
  projectId: string;
}

// ─── Info tooltip ─────────────────────────────────────────────────────────────

const InfoTooltip = ({ text }: { text: string }) => (
  <TooltipProvider delayDuration={200}>
    <Tooltip>
      <TooltipTrigger asChild>
        <Info className="w-4 h-4 text-muted-foreground hover:text-foreground cursor-help flex-shrink-0 transition-colors" />
      </TooltipTrigger>
      <TooltipContent side="right" className="max-w-xs text-xs leading-relaxed">
        {text}
      </TooltipContent>
    </Tooltip>
  </TooltipProvider>
);

// ─── Helpers ──────────────────────────────────────────────────────────────────

const fmt = (n: number) =>
  n >= 1_000_000
    ? (n / 1_000_000).toFixed(1) + "M"
    : n >= 1_000
    ? (n / 1_000).toFixed(1) + "K"
    : n.toString();

const COMPLEXITY_LEVEL = (score: number) => {
  if (score <= 10) return { label: "Low", cls: "bg-emerald-500/20 text-emerald-400" };
  if (score <= 20) return { label: "Medium", cls: "bg-amber-500/20 text-amber-400" };
  if (score <= 50) return { label: "High", cls: "bg-orange-500/20 text-orange-400" };
  return { label: "Critical", cls: "bg-red-500/20 text-red-400" };
};

const INTEGRATION_TYPE_ICONS: Record<string, string> = {
  database: "🗄️",
  external_api: "🌐",
  messaging: "📨",
  cloud_storage: "☁️",
  file_transfer: "📁",
  notification: "📧",
  authentication: "🔐",
  file_system: "💾",
};

// ─── Tech Stack Distribution Panel ────────────────────────────────────────────

const TechStackPanel = ({ data }: { data: TechStackData }) => {
  const topLangs = data.languages.slice(0, 10);
  const maxLines = topLangs[0]?.lines || 1;

  return (
    <Card className="p-6 shadow-medium">
      <div className="flex items-center justify-between mb-5">
        <h3 className="text-lg font-semibold flex items-center gap-2">
          <Layers className="w-5 h-5 text-primary" />
          Tech Stack Distribution
          <InfoTooltip text="Shows which programming languages make up your codebase — by file count, lines of code, and percentage. Use this to understand what skills the migration team needs and how much effort each technology area represents." />
        </h3>
        <div className="flex gap-3 text-sm text-muted-foreground">
          <span>
            <span className="text-foreground font-medium">{fmt(data.total_lines)}</span> LOC
          </span>
          <span>
            <span className="text-foreground font-medium">{data.total_files}</span> files
          </span>
        </div>
      </div>

      <div className="space-y-3">
        {topLangs.map((lang) => (
          <div key={lang.name}>
            <div className="flex items-center justify-between mb-1">
              <div className="flex items-center gap-2">
                <div
                  className="w-3 h-3 rounded-sm flex-shrink-0"
                  style={{ backgroundColor: lang.color }}
                />
                <span className="text-sm font-medium capitalize">{lang.name}</span>
                <span className="text-xs text-muted-foreground">
                  {lang.files} {lang.files === 1 ? "file" : "files"}
                </span>
              </div>
              <div className="flex items-center gap-3 text-sm">
                <span className="text-muted-foreground">{fmt(lang.lines)} LOC</span>
                <span
                  className="font-semibold w-12 text-right"
                  style={{ color: lang.color }}
                >
                  {lang.percentage}%
                </span>
              </div>
            </div>
            <div className="h-2 bg-muted rounded-full overflow-hidden">
              <div
                className="h-full rounded-full transition-all duration-700"
                style={{
                  width: `${(lang.lines / maxLines) * 100}%`,
                  backgroundColor: lang.color,
                  opacity: 0.85,
                }}
              />
            </div>
          </div>
        ))}
      </div>

      {/* Summary donut-style legend */}
      <div className="mt-5 pt-4 border-t border-border flex flex-wrap gap-2">
        {topLangs.map((lang) => (
          <div
            key={lang.name}
            className="flex items-center gap-1.5 px-2 py-1 rounded-full text-xs"
            style={{ backgroundColor: lang.color + "22", border: `1px solid ${lang.color}44` }}
          >
            <div className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: lang.color }} />
            <span style={{ color: lang.color }} className="font-medium capitalize">
              {lang.name}
            </span>
            <span className="text-muted-foreground">{lang.percentage}%</span>
          </div>
        ))}
      </div>
    </Card>
  );
};

// ─── Cyclomatic Complexity Panel ───────────────────────────────────────────────

const ComplexityPanel = ({ data }: { data: TechStackData["complexity"] }) => {
  const [showAll, setShowAll] = useState(false);
  const hotspots = showAll ? data.hotspots : data.hotspots.slice(0, 8);
  const dist = data.distribution;
  const total = dist.low + dist.medium + dist.high + dist.critical || 1;

  const bars = [
    { label: "Low ≤10", value: dist.low, cls: "bg-emerald-500" },
    { label: "Medium ≤20", value: dist.medium, cls: "bg-amber-500" },
    { label: "High ≤50", value: dist.high, cls: "bg-orange-500" },
    { label: "Critical >50", value: dist.critical, cls: "bg-red-500" },
  ];

  return (
    <Card className="p-6 shadow-medium">
      <div className="flex items-center justify-between mb-5">
        <h3 className="text-lg font-semibold flex items-center gap-2">
          <Activity className="w-5 h-5 text-amber-400" />
          Cyclomatic Complexity
          <InfoTooltip text="Measures how many independent logical paths exist through each file. A higher score means more branching (if/else/loops) and harder-to-test code. Score guide: ≤10 Low (safe to migrate), 11–20 Moderate (add tests first), 21–50 High (refactor before migrating), >50 Critical (break apart before touching). The 'avg CC' shown is the average across all files." />
        </h3>
        <div className="text-center">
          <div
            className={`text-2xl font-bold ${
              data.average <= 10
                ? "text-emerald-400"
                : data.average <= 20
                ? "text-amber-400"
                : "text-red-400"
            }`}
          >
            {data.average}
          </div>
          <div className="text-xs text-muted-foreground">avg CC</div>
        </div>
      </div>

      {/* Distribution bar */}
      <div className="mb-4">
        <p className="text-xs text-muted-foreground mb-2">Distribution across {data.total_files} files</p>
        <div className="flex h-4 rounded-full overflow-hidden gap-0.5">
          {bars.map((b) =>
            b.value > 0 ? (
              <div
                key={b.label}
                className={`${b.cls} transition-all`}
                style={{ width: `${(b.value / total) * 100}%` }}
                title={`${b.label}: ${b.value} files`}
              />
            ) : null
          )}
        </div>
        <div className="flex flex-wrap gap-3 mt-2">
          {bars.map((b) => (
            <div key={b.label} className="flex items-center gap-1 text-xs text-muted-foreground">
              <div className={`w-2 h-2 rounded-sm ${b.cls}`} />
              {b.label}: {b.value}
            </div>
          ))}
        </div>
      </div>

      {/* Hotspots table */}
      {data.hotspots.length > 0 && (
        <>
          <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide mb-2">
            Top Complexity Hotspots
          </p>
          <div className="space-y-1.5">
            {hotspots.map((h, i) => {
              const level = COMPLEXITY_LEVEL(h.score);
              return (
                <div
                  key={i}
                  className="flex items-center justify-between px-3 py-2 rounded-md bg-muted/40 hover:bg-muted/70 transition-colors"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-xs text-muted-foreground w-4 flex-shrink-0">{i + 1}</span>
                    <Code className="w-3 h-3 text-muted-foreground flex-shrink-0" />
                    <span className="text-sm truncate" title={h.full_path}>
                      {h.file}
                    </span>
                    <span className="text-xs text-muted-foreground capitalize hidden sm:inline">
                      ({h.language})
                    </span>
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <span className="text-sm font-semibold">{h.score}</span>
                    <Badge className={`text-xs px-1.5 py-0 ${level.cls}`}>{level.label}</Badge>
                  </div>
                </div>
              );
            })}
          </div>
          {data.hotspots.length > 8 && (
            <Button
              variant="ghost"
              size="sm"
              className="mt-2 w-full text-xs"
              onClick={() => setShowAll(!showAll)}
            >
              {showAll ? (
                <>
                  <ChevronUp className="w-3 h-3 mr-1" /> Show less
                </>
              ) : (
                <>
                  <ChevronDown className="w-3 h-3 mr-1" /> Show all {data.hotspots.length} files
                </>
              )}
            </Button>
          )}
        </>
      )}
    </Card>
  );
};

// ─── Integrations Map Panel ────────────────────────────────────────────────────

const INTEGRATION_TYPE_ORDER = [
  "database",
  "external_api",
  "messaging",
  "cloud_storage",
  "file_transfer",
  "notification",
  "authentication",
  "file_system",
];

const IntegrationsPanel = ({ integrations }: { integrations: TechStackData["integrations"] }) => {
  if (integrations.length === 0) {
    return (
      <Card className="p-6 shadow-medium">
        <h3 className="text-lg font-semibold flex items-center gap-2 mb-3">
          <Link2 className="w-5 h-5 text-cyan-400" />
          Integration Map
          <InfoTooltip text="Detects every external system your codebase connects to — databases, REST/SOAP APIs, messaging queues, cloud storage, SFTP, email, authentication (LDAP/AD), and file systems. Each integration must be re-established when migrating. The count shows how many times that connection appears across files." />
        </h3>
        <p className="text-sm text-muted-foreground text-center py-6">
          No integration patterns detected in the uploaded code.
        </p>
      </Card>
    );
  }

  // Group by type
  const grouped: Record<string, typeof integrations> = {};
  for (const intg of integrations) {
    if (!grouped[intg.type]) grouped[intg.type] = [];
    grouped[intg.type].push(intg);
  }

  return (
    <Card className="p-6 shadow-medium">
      <div className="flex items-center justify-between mb-5">
        <h3 className="text-lg font-semibold flex items-center gap-2">
          <Link2 className="w-5 h-5 text-cyan-400" />
          Integration Map
          <InfoTooltip text="Detects every external system your codebase connects to — databases, REST/SOAP APIs, messaging queues, cloud storage, SFTP, email, authentication (LDAP/AD), and file systems. Each integration must be re-established when migrating. The count shows how many times that connection appears across files." />
        </h3>
        <Badge variant="outline">{integrations.length} detected</Badge>
      </div>

      <div className="space-y-5">
        {INTEGRATION_TYPE_ORDER.filter((t) => grouped[t]).map((type) => (
          <div key={type}>
            <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground mb-2 flex items-center gap-1.5">
              <span>{INTEGRATION_TYPE_ICONS[type] || "🔌"}</span>
              {type.replace("_", " ")}
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {grouped[type].map((intg) => (
                <div
                  key={intg.name}
                  className="flex items-start gap-3 px-3 py-2.5 rounded-lg border"
                  style={{ borderColor: intg.color + "44", backgroundColor: intg.color + "11" }}
                >
                  <div
                    className="w-2.5 h-2.5 rounded-full mt-1 flex-shrink-0"
                    style={{ backgroundColor: intg.color }}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1">
                      <p className="text-sm font-medium truncate">{intg.name}</p>
                      <span className="text-xs text-muted-foreground flex-shrink-0">
                        {intg.occurrences}×
                      </span>
                    </div>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      {intg.files} {intg.files === 1 ? "file" : "files"} —{" "}
                      {intg.file_names.slice(0, 2).join(", ")}
                      {intg.file_names.length > 2 && ` +${intg.file_names.length - 2} more`}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
};

// ─── Entry Points Panel ────────────────────────────────────────────────────────

const EntryPointsPanel = ({ entryPoints }: { entryPoints: TechStackData["entry_points"] }) => {
  if (entryPoints.length === 0) return null;

  const ENTRY_COLORS: Record<string, string> = {
    "Application Entry": "#22d3ee",
    "API Endpoint": "#a78bfa",
    "MVC Controller": "#4ade80",
    "Scheduled Job": "#fb923c",
    "Message Consumer": "#f472b6",
    "Event Handler": "#facc15",
  };

  return (
    <Card className="p-6 shadow-medium">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold flex items-center gap-2">
          <Terminal className="w-5 h-5 text-violet-400" />
          Entry Points & Controllers
          <InfoTooltip text="The 'front doors' of your application — files that receive external calls. These define the public API surface that the new system must replicate exactly. Types: Application Entry (main/startup), API Endpoint (REST routes), MVC Controller, Scheduled Job (cron), Message Consumer (queue listeners), Event Handler." />
        </h3>
        <Badge variant="outline">{entryPoints.length} found</Badge>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {entryPoints.map((ep, i) => {
          const color = ENTRY_COLORS[ep.type] || "#94a3b8";
          return (
            <div
              key={i}
              className="flex items-center gap-3 px-3 py-2 rounded-lg bg-muted/40"
            >
              <div
                className="w-2 h-2 rounded-full flex-shrink-0"
                style={{ backgroundColor: color }}
              />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium truncate" title={ep.full_path}>
                  {ep.file}
                </p>
                <div className="flex items-center gap-2 mt-0.5">
                  <span
                    className="text-xs px-1.5 py-0.5 rounded"
                    style={{ backgroundColor: color + "22", color }}
                  >
                    {ep.type}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {ep.count} {ep.count === 1 ? "match" : "matches"}
                  </span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
};

// ─── Force-directed Knowledge Graph ───────────────────────────────────────────

interface NodePos extends KnowledgeGraphNode {
  x: number;
  y: number;
  vx: number;
  vy: number;
}

const KnowledgeGraph = ({
  nodes,
  edges,
  groups,
}: {
  nodes: KnowledgeGraphNode[];
  edges: KnowledgeGraphEdge[];
  groups: KnowledgeGraphGroup[];
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const [nodePositions, setNodePositions] = useState<NodePos[]>([]);
  const [zoom, setZoom] = useState(1.5);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [selectedNode, setSelectedNode] = useState<NodePos | null>(null);
  const animFrameRef = useRef<number>(0);
  const stateRef = useRef<NodePos[]>([]);

  // Initialise positions grouped by module
  useEffect(() => {
    if (!nodes.length) return;

    // Place nodes in clusters by group
    const groupList = Array.from(new Set(nodes.map((n) => n.group || "_root")));
    const groupCount = groupList.length;
    const cx = 400, cy = 300;
    const clusterR = Math.min(200, 60 + groupCount * 20);

    const initialPos: NodePos[] = nodes.map((n) => {
      const gi = groupList.indexOf(n.group || "_root");
      const angle = (2 * Math.PI * gi) / groupCount;
      const gx = cx + clusterR * Math.cos(angle);
      const gy = cy + clusterR * Math.sin(angle);
      // Scatter within cluster
      const scatter = 35;
      return {
        ...n,
        x: gx + (Math.random() - 0.5) * scatter,
        y: gy + (Math.random() - 0.5) * scatter,
        vx: 0,
        vy: 0,
      };
    });
    stateRef.current = initialPos;
    setNodePositions([...initialPos]);
  }, [nodes]);

  // Force simulation
  useEffect(() => {
    if (!stateRef.current.length) return;
    let frame = 0;

    const tick = () => {
      const ns = stateRef.current;
      const edgeMap = new Map<string, { id: string; weight: number }[]>();
      edges.forEach((e) => {
        if (!edgeMap.has(e.source)) edgeMap.set(e.source, []);
        if (!edgeMap.has(e.target)) edgeMap.set(e.target, []);
        edgeMap.get(e.source)!.push({ id: e.target, weight: e.weight || 1 });
        edgeMap.get(e.target)!.push({ id: e.source, weight: e.weight || 1 });
      });

      for (let i = 0; i < ns.length; i++) {
        let fx = 0, fy = 0;

        // Repulsion
        for (let j = 0; j < ns.length; j++) {
          if (i === j) continue;
          const dx = ns[i].x - ns[j].x;
          const dy = ns[i].y - ns[j].y;
          const dist = Math.sqrt(dx * dx + dy * dy) || 1;
          // Stronger repulsion for different groups
          const sameGroup = ns[i].group === ns[j].group;
          const repForce = sameGroup ? 1800 : 3500;
          const force = repForce / (dist * dist);
          fx += (dx / dist) * force;
          fy += (dy / dist) * force;
        }

        // Spring attraction along edges
        const neighbors = edgeMap.get(ns[i].id) || [];
        neighbors.forEach(({ id: nid, weight }) => {
          const nb = ns.find((n) => n.id === nid);
          if (!nb) return;
          const dx = nb.x - ns[i].x;
          const dy = nb.y - ns[i].y;
          const dist = Math.sqrt(dx * dx + dy * dy) || 1;
          const idealLen = weight >= 2 ? 60 : 140;
          const spring = (dist - idealLen) * 0.025 * weight;
          fx += (dx / dist) * spring;
          fy += (dy / dist) * spring;
        });

        // Gravity toward centre
        fx += (400 - ns[i].x) * 0.002;
        fy += (300 - ns[i].y) * 0.002;

        ns[i].vx = (ns[i].vx + fx) * 0.65;
        ns[i].vy = (ns[i].vy + fy) * 0.65;
        const speed = Math.sqrt(ns[i].vx ** 2 + ns[i].vy ** 2);
        if (speed > 8) { ns[i].vx *= 8 / speed; ns[i].vy *= 8 / speed; }
        ns[i].x += ns[i].vx;
        ns[i].y += ns[i].vy;
      }
      stateRef.current = [...ns];
      frame++;
      if (frame < 150) {
        setNodePositions([...ns]);
        animFrameRef.current = requestAnimationFrame(tick);
      } else {
        setNodePositions([...ns]);
      }
    };

    animFrameRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(animFrameRef.current);
  }, [nodes.length, edges]);

  const handleWheel = useCallback((e: React.WheelEvent) => {
    e.preventDefault();
    setZoom((z) => Math.max(0.3, Math.min(4, z - e.deltaY * 0.001)));
  }, []);

  const resetView = () => { setZoom(1.5); setPan({ x: 0, y: 0 }); };

  const pos = nodePositions.length ? nodePositions : [];
  const idToPos = new Map(pos.map((n) => [n.id, n]));

  return (
    <div className="relative">
      {/* Controls */}
      <div className="absolute top-2 right-2 z-10 flex gap-1">
        <Button variant="outline" size="sm" className="w-7 h-7 p-0" onClick={() => setZoom((z) => Math.min(4, z + 0.3))}>
          <ZoomIn className="w-3 h-3" />
        </Button>
        <Button variant="outline" size="sm" className="w-7 h-7 p-0" onClick={() => setZoom((z) => Math.max(0.3, z - 0.3))}>
          <ZoomOut className="w-3 h-3" />
        </Button>
        <Button variant="outline" size="sm" className="w-7 h-7 p-0" onClick={resetView}>
          <RotateCcw className="w-3 h-3" />
        </Button>
      </div>

      {/* Entity type legend */}
      {groups.length > 0 && (
        <div className="absolute bottom-2 left-2 z-10 flex flex-wrap gap-1.5 max-w-sm">
          {groups.map((g: any) => (
            <div key={g.id} className="flex items-center gap-1 text-xs px-1.5 py-0.5 rounded"
              style={{ backgroundColor: g.color + "22", border: `1px solid ${g.color}44` }}>
              <span>{g.icon}</span>
              <span style={{ color: g.color }}>{g.label}</span>
              {g.count !== undefined && <span className="text-muted-foreground">({g.count})</span>}
            </div>
          ))}
        </div>
      )}

      <svg
        ref={svgRef}
        width="100%"
        viewBox="0 0 800 600"
        className="bg-card border border-border rounded-lg cursor-grab"
        style={{ height: 500 }}
        onWheel={handleWheel}
      >
        <g
          transform={`translate(${pan.x}, ${pan.y}) scale(${zoom}) translate(${400 * (1 / zoom - 1)}, ${300 * (1 / zoom - 1)})`}
        >
          {/* Edges — structural stronger, dependency dashed, same-type medium */}
          {edges.map((e, i) => {
            const src = idToPos.get(e.source);
            const tgt = idToPos.get(e.target);
            if (!src || !tgt) return null;
            const w = (e as any).weight || 1;
            const etype = (e as any).type || "";
            const isStructural = etype === "structural";
            const isDep = etype === "dependency";
            return (
              <line
                key={i}
                x1={src.x} y1={src.y}
                x2={tgt.x} y2={tgt.y}
                stroke={isStructural ? src.color : isDep ? "#f59e0b" : "hsl(220 20% 40%)"}
                strokeWidth={isStructural ? 1.5 : isDep ? 0.8 : 1.0}
                strokeOpacity={isStructural ? 0.5 : isDep ? 0.35 : 0.4}
                strokeDasharray={isDep ? "4 3" : undefined}
              />
            );
          })}

          {/* Nodes */}
          {pos.map((n) => {
            const isSelected = selectedNode?.id === n.id;
            const radius = Math.min(18, 6 + (n.chunk_count || 1) * 1.5);
            return (
              <g
                key={n.id}
                transform={`translate(${n.x}, ${n.y})`}
                className="cursor-pointer"
                onClick={() => setSelectedNode(isSelected ? null : n)}
              >
                {isSelected && (
                  <circle r={radius + 5} fill={n.color} fillOpacity={0.2} />
                )}
                <circle
                  r={radius}
                  fill={n.color}
                  fillOpacity={0.85}
                  stroke={isSelected ? n.color : "transparent"}
                  strokeWidth={2}
                />
                <text
                  textAnchor="middle"
                  dy={radius + 11}
                  fontSize={7.5}
                  fill="hsl(210 18% 70%)"
                  className="select-none pointer-events-none"
                >
                  {n.label.length > 16 ? n.label.slice(0, 16) + "…" : n.label}
                </text>
              </g>
            );
          })}
        </g>
      </svg>

      {/* Node detail popup */}
      {selectedNode && (
        <div className="absolute top-10 left-3 z-20 bg-card border border-border rounded-lg p-3 text-xs shadow-strong max-w-[260px]">
          <p className="font-semibold text-foreground mb-1 truncate" title={(selectedNode as any).full_path || selectedNode.label}>
            {selectedNode.label}
          </p>
          <div className="flex flex-wrap gap-1 mb-1">
            {(selectedNode as any).entity_type && (
              <span className="px-1.5 py-0.5 rounded text-xs font-medium"
                style={{ backgroundColor: selectedNode.color + "33", color: selectedNode.color }}>
                {(selectedNode as any).icon || ""} {(selectedNode as any).entity_type}
              </span>
            )}
            {(selectedNode as any).language && (
              <span className="px-1.5 py-0.5 rounded text-xs bg-muted text-muted-foreground">
                {(selectedNode as any).language}
              </span>
            )}
          </div>
          {(selectedNode as any).module && (
            <p className="text-muted-foreground">Module: <span className="text-foreground">{(selectedNode as any).module}</span></p>
          )}
          {selectedNode.chunk_count !== undefined && (
            <p className="text-muted-foreground mt-0.5">
              {selectedNode.chunk_count} chunk{selectedNode.chunk_count !== 1 ? "s" : ""} indexed
            </p>
          )}
        </div>
      )}
    </div>
  );
};

// ─── Main Component ───────────────────────────────────────────────────────────

export const InsightsTab = ({ projectId }: InsightsTabProps) => {
  const [insights, setInsights] = useState<Insights | null>(null);
  const [techStack, setTechStack] = useState<TechStackData | null>(null);
  const [graphData, setGraphData] = useState<{
    nodes: KnowledgeGraphNode[];
    edges: KnowledgeGraphEdge[];
    groups: KnowledgeGraphGroup[];
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [techLoading, setTechLoading] = useState(true);
  const [graphLoading, setGraphLoading] = useState(true);
  const { toast } = useToast();

  useEffect(() => {
    loadInsights();
    loadTechStack();
    loadGraph();
  }, [projectId]);

  const loadInsights = async () => {
    try {
      const data = await api.getInsights(projectId);
      setInsights(data);
    } catch (error) {
      console.error("Error loading insights:", error);
    } finally {
      setLoading(false);
    }
  };

  const loadTechStack = async () => {
    try {
      const data = await api.getTechStack(projectId);
      setTechStack(data);
    } catch (error) {
      console.error("Error loading tech stack:", error);
      toast({ title: "Error", description: "Failed to load tech stack analysis", variant: "destructive" });
    } finally {
      setTechLoading(false);
    }
  };

  const loadGraph = async () => {
    try {
      const data = await api.getKnowledgeGraph(projectId);
      setGraphData(data);
    } catch (error) {
      console.error("Error loading knowledge graph:", error);
    } finally {
      setGraphLoading(false);
    }
  };

  return (
    <div className="space-y-6">

      {/* ── Tech Stack Distribution ── */}
      {techLoading ? (
        <Card className="p-6 shadow-medium flex items-center justify-center h-48">
          <Loader2 className="w-6 h-6 animate-spin text-primary" />
        </Card>
      ) : techStack && techStack.languages.length > 0 ? (
        <TechStackPanel data={techStack} />
      ) : (
        <Card className="p-6 shadow-medium">
          <h3 className="text-lg font-semibold flex items-center gap-2 mb-3">
            <Layers className="w-5 h-5 text-primary" />
            Tech Stack Distribution
          </h3>
          <p className="text-sm text-muted-foreground text-center py-6">
            Upload and index files to see tech stack analysis.
          </p>
        </Card>
      )}

      {/* ── Cyclomatic Complexity ── */}
      {!techLoading && techStack && techStack.complexity.total_files > 0 && (
        <ComplexityPanel data={techStack.complexity} />
      )}

      {/* ── Integrations Map ── */}
      {!techLoading && techStack && (
        <IntegrationsPanel integrations={techStack.integrations} />
      )}

      {/* ── Knowledge Graph ── */}
      <Card className="p-6 shadow-medium">
        <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
          <Network className="w-5 h-5 text-primary" />
          Knowledge Graph
          <InfoTooltip text="A visual map of your codebase. Each node is a file or module — larger nodes have more indexed content. Edges show relationships (calls, imports, dependencies). Tightly connected clusters are high-risk to change. Isolated nodes can be migrated independently. Click any node to inspect its details." />
          <Badge variant="outline" className="text-xs ml-auto">Module Grouped</Badge>
        </h3>
        {graphLoading ? (
          <div className="flex items-center justify-center h-48">
            <Loader2 className="w-6 h-6 animate-spin text-primary" />
          </div>
        ) : graphData && graphData.nodes.length > 0 ? (
          <KnowledgeGraph
            nodes={graphData.nodes}
            edges={graphData.edges}
            groups={graphData.groups || []}
          />
        ) : (
          <div className="flex flex-col items-center justify-center h-48 text-muted-foreground">
            <Network className="w-10 h-10 mb-2 opacity-30" />
            <p className="text-sm">No graph data yet — upload and process files first</p>
          </div>
        )}
      </Card>

      {/* ── DB Optimizations + Modernization ── */}
      {loading ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="w-8 h-8 animate-spin text-primary" />
        </div>
      ) : insights ? (
        <>
          {insights.db_optimizations?.length > 0 && (
            <Card className="p-6 shadow-medium">
              <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                <Database className="w-5 h-5 text-accent" />
                Database Optimization Suggestions
                <InfoTooltip text="Database anti-patterns detected in your SQL code — missing indexes, SELECT * queries, lack of foreign keys, denormalization, and oversized schemas. High impact = fix before or during migration to avoid carrying performance problems into the new system. Medium = review during design phase." />
              </h3>
              <div className="space-y-3">
                {insights.db_optimizations.map((opt, idx) => {
                  const Icon = opt.impact === "high" ? AlertCircle : Lightbulb;
                  return (
                    <div key={idx} className="flex items-start gap-3 p-4 rounded-lg border">
                      <Icon
                        className={`w-5 h-5 flex-shrink-0 mt-0.5 ${
                          opt.impact === "high" ? "text-warning" : "text-primary"
                        }`}
                      />
                      <div>
                        <p className="font-medium text-sm">{opt.issue}</p>
                        <p className="text-xs text-muted-foreground mt-1">{opt.recommendation}</p>
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}

          {insights.modernization_recommendations?.length > 0 && (
            <Card className="p-6 shadow-medium">
              <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                <Cloud className="w-5 h-5 text-primary" />
                Modernization Recommendations
                <InfoTooltip text="AI-generated strategic roadmap derived from your actual codebase — not generic advice. Each recommendation shows the current state, what to move to, estimated effort in weeks, and priority. High priority items should be addressed in the first migration phase. Use these as input to your project planning." />
              </h3>
              <div className="space-y-3">
                {insights.modernization_recommendations.map((rec, idx) => (
                  <div key={idx} className="flex items-start gap-3 p-4 rounded-lg border">
                    <TrendingUp className="w-5 h-5 text-primary flex-shrink-0 mt-0.5" />
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-1">
                        <p className="font-medium text-sm">{rec.category}</p>
                        <Badge variant="outline" className="text-xs">
                          {rec.effort} effort
                        </Badge>
                        <Badge
                          className={`text-xs ${
                            rec.priority === "high"
                              ? "bg-destructive/10 text-destructive"
                              : rec.priority === "medium"
                              ? "bg-warning/10 text-warning"
                              : "bg-muted text-muted-foreground"
                          }`}
                        >
                          {rec.priority}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        <span className="text-foreground/60">Current:</span> {rec.current} →{" "}
                        <span className="text-primary">{rec.recommended}</span>
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </>
      ) : null}
    </div>
  );
};
