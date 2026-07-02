import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  BarChart3, FileText, Plus, Folder, Loader2, Coins,
  Film, ShieldCheck, TrendingUp, Search, Wand2,
} from "lucide-react";
import { useState, useEffect } from "react";
import { RecentActivity } from "./dashboard/RecentActivity";
import { api, Project, DashboardStats, ExtendedStats } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";
import { useNavigate } from "react-router-dom";

const formatNumber = (num: number): string => {
  if (num >= 1_000_000) return (num / 1_000_000).toFixed(1).replace(/\.0$/, "") + "M";
  if (num >= 1_000)     return (num / 1_000).toFixed(1).replace(/\.0$/, "") + "K";
  return num.toString();
};

const formatCost = (cost: number): string =>
  cost >= 1000 ? "$" + formatNumber(cost) : "$" + cost.toFixed(2).replace(/\.00$/, "");

const STATUS_COLOR: Record<string, string> = {
  pending:    "bg-yellow-500/10 text-yellow-500",
  processing: "bg-blue-500/10 text-blue-400",
  ready:      "bg-emerald-500/10 text-emerald-400",
  failed:     "bg-red-500/10 text-red-400",
};

export const Dashboard = () => {
  const [projects, setProjects] = useState<Project[]>([]);
  const [stats, setStats]       = useState<DashboardStats | null>(null);
  const [extStats, setExtStats] = useState<ExtendedStats | null>(null);
  const [loading, setLoading]   = useState(true);
  const navigate = useNavigate();
  const { toast } = useToast();

  useEffect(() => { loadData(); }, []);

  const loadData = async () => {
    try {
      const [projectsData, statsData, extData] = await Promise.all([
        api.listProjects({ limit: 20 }),
        api.getStats(),
        api.getExtendedStats().catch(() => null),
      ]);
      setProjects(projectsData);
      setStats(statsData);
      setExtStats(extData);
    } catch {
      toast({ title: "Error", description: "Failed to load data. Check backend is running.", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  const qualityColor =
    (extStats?.avg_quality_score ?? 0) >= 80 ? "text-emerald-400" :
    (extStats?.avg_quality_score ?? 0) >= 60 ? "text-amber-400"   : "text-red-400";

  return (
    <div className="min-h-screen bg-background">

      {/* ── Header ────────────────────────────────────────────────── */}
      <header className="border-b border-border bg-card/80 backdrop-blur-sm sticky top-0 z-50">
        <div className="container mx-auto px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg gradient-primary flex items-center justify-center">
              <Folder className="w-4 h-4 text-primary-foreground" />
            </div>
            <div>
              <h1 className="text-base font-bold text-gradient-primary leading-tight">Core Knowledge Fabric Engine</h1>
              <p className="text-[11px] text-muted-foreground">Enterprise Knowledge Fabric for IT — Development, Reengineering and Reliability Engineering</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {/* ── Patent badge ── */}
            <div className="inline-flex flex-col items-center justify-center bg-amber-400 rounded px-3 py-0.5 border border-amber-500 shadow-sm">
              <span className="text-[9px] font-black tracking-widest uppercase text-stone-900 leading-tight">PATENT FILED</span>
              <span className="text-[9px] font-bold tracking-widest text-stone-900 leading-tight">154270-005</span>
            </div>
            <Button variant="outline" size="sm" onClick={() => navigate("/resources")}>
              <Film className="w-3.5 h-3.5 mr-1.5 text-purple-400" />
              Resources
            </Button>
            <Button variant="outline" size="sm" onClick={() => navigate("/agent-studio")}>
              <Wand2 className="w-3.5 h-3.5 mr-1.5 text-violet-400" />
              Agent Studio
            </Button>
            <Button size="sm" onClick={() => navigate("/projects/new")} className="gradient-primary text-primary-foreground">
              <Plus className="w-3.5 h-3.5 mr-1.5" />
              New Project
            </Button>
          </div>
        </div>
      </header>

      <main className="container mx-auto px-6 py-6 space-y-6">

        {/* ── Stats row ─────────────────────────────────────────────── */}
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">

          {/* Projects */}
          <Card className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <Folder className="w-3.5 h-3.5 text-cyan-400" />
              <span className="text-xs text-muted-foreground">Projects</span>
            </div>
            <p className="text-2xl font-bold">{stats?.projects.total ?? projects.length}</p>
            <p className="text-[11px] text-muted-foreground">+{stats?.projects.this_month ?? 0} this month</p>
          </Card>

          {/* Deliverables */}
          <Card className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <FileText className="w-3.5 h-3.5 text-blue-400" />
              <span className="text-xs text-muted-foreground">Deliverables</span>
            </div>
            <p className="text-2xl font-bold">{stats?.deliverables.total ?? 0}</p>
            <p className="text-[11px] text-muted-foreground">+{stats?.deliverables.today ?? 0} today</p>
          </Card>

          {/* Tokens */}
          <Card className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <BarChart3 className="w-3.5 h-3.5 text-violet-400" />
              <span className="text-xs text-muted-foreground">Tokens</span>
            </div>
            <p className="text-2xl font-bold">{formatNumber(stats?.tokens.total ?? 0)}</p>
            <p className="text-[11px] text-muted-foreground">{formatNumber(stats?.tokens.today ?? 0)} today</p>
          </Card>

          {/* Cost */}
          <Card className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <Coins className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-xs text-muted-foreground">Cost</span>
            </div>
            <p className="text-2xl font-bold">{formatCost(stats?.cost.total ?? 0)}</p>
            <p className="text-[11px] text-muted-foreground">{formatCost(stats?.cost.today ?? 0)} today</p>
          </Card>

          {/* Avg Quality */}
          <Card className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-xs text-muted-foreground">Avg Quality</span>
            </div>
            <p className={`text-2xl font-bold ${extStats ? qualityColor : "text-muted-foreground"}`}>
              {extStats ? `${Math.round(extStats.avg_quality_score)}%` : "—"}
            </p>
            <p className="text-[11px] text-muted-foreground">{extStats?.total_artifacts ?? 0} artifacts</p>
          </Card>

          {/* Most Generated */}
          <Card className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <TrendingUp className="w-3.5 h-3.5 text-cyan-400" />
              <span className="text-xs text-muted-foreground">Top Artifact</span>
            </div>
            <p className="text-base font-bold uppercase truncate">
              {extStats?.trending_type
                ? extStats.trending_type.replace(/_/g, " ")
                : <span className="text-muted-foreground text-sm">—</span>}
            </p>
            <p className="text-[11px] text-muted-foreground">
              {extStats?.trending_count ? `${extStats.trending_count}x generated` : "no data yet"}
            </p>
          </Card>

        </div>

        {/* ── Search hint strip ─────────────────────────────────────── */}
        <button
          className="w-full flex items-center gap-3 px-4 py-2.5 rounded-lg border border-border bg-card/50 hover:border-primary/40 hover:bg-card transition-colors text-left"
          onClick={() => window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true, bubbles: true }))}
        >
          <Search className="w-4 h-4 text-muted-foreground flex-shrink-0" />
          <span className="text-sm text-muted-foreground">Search across all projects and artifacts…</span>
          <kbd className="ml-auto text-[11px] px-1.5 py-0.5 rounded border border-border bg-muted text-muted-foreground">⌘K</kbd>
        </button>

        {/* ── Projects + Activity ───────────────────────────────────── */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

          {/* Projects list */}
          <Card className="lg:col-span-2 p-5">
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-semibold">Projects</h3>
              <span className="text-xs text-muted-foreground">{projects.length} total</span>
            </div>

            {loading ? (
              <div className="flex items-center justify-center py-10">
                <Loader2 className="w-6 h-6 animate-spin text-primary" />
              </div>
            ) : projects.length === 0 ? (
              <div className="text-center py-10">
                <p className="text-sm text-muted-foreground mb-3">No projects yet</p>
                <Button size="sm" variant="outline" onClick={() => navigate("/projects/new")}>
                  <Plus className="w-3.5 h-3.5 mr-1.5" />
                  Create First Project
                </Button>
              </div>
            ) : (
              <div className="space-y-1.5 max-h-[420px] overflow-y-auto pr-1">
                {projects.map((project) => (
                  <div
                    key={project.id}
                    onClick={() => navigate(`/projects/${project.id}`)}
                    className="flex items-center justify-between px-3 py-2.5 rounded-lg hover:bg-muted/60 cursor-pointer transition-colors group"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-medium truncate group-hover:text-primary transition-colors">
                        {project.name}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {project.file_count} files
                        {project.domain && ` · ${project.domain}`}
                        {project.environment && ` · ${project.environment}`}
                      </p>
                    </div>
                    <Badge
                      variant="secondary"
                      className={`ml-3 flex-shrink-0 text-[10px] px-2 py-0.5 ${STATUS_COLOR[project.status] ?? "bg-muted text-muted-foreground"}`}
                    >
                      {project.status}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <RecentActivity />
        </div>

      </main>
    </div>
  );
};
