import { useState, useEffect, useRef } from "react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import {
  FileText, Download, RefreshCw, DollarSign, Clock, CheckCircle2,
  Play, Loader2, ShieldCheck, MessageSquare, ChevronDown, ChevronUp,
  Star, Package, Zap, History, Info, Users,
} from "lucide-react";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  Tooltip, TooltipContent, TooltipProvider, TooltipTrigger,
} from "@/components/ui/tooltip";
import { api, Analysis, AnalysisProgress, downloadFile } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";
import { AgentWorkflowPanel } from "./AgentWorkflowPanel";
import { VersionHistoryPanel } from "./VersionHistoryPanel";

interface DeliverablesTabProps {
  projectId: string;
  onRunningCountChange?: (count: number) => void;
}

const formatEta = (seconds: number): string => {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return secs > 0 ? `${mins}m ${secs}s` : `${mins}m`;
  }
  const hours = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  return mins > 0 ? `${hours}h ${mins}m` : `${hours}h`;
};

const DELIVERABLE_TYPES = [
  {
    type: "reverse_eng",
    name: "Reverse Engineering Document",
    shortName: "REVERSE_ENG",
    useCase: "modernization",
    description: "Reconstructs full documentation from existing code with no original docs. Produces a module inventory, business logic catalogue, data flow diagrams, integration map, and technical debt register. Best starting point — run this first to understand what you have before generating any other artifact.",
    sections: 10,
    dependsOn: [],
    generates: "Module inventory · Business logic catalogue · Data flow · Integration map · Technical debt register",
  },
  {
    type: "brd",
    name: "Business Requirements (BRD)",
    shortName: "BRD",
    useCase: "modernization",
    description: "Captures the WHAT and WHY of the system from a business perspective. Documents business objectives, stakeholder requirements, business rules, scope boundaries, and success metrics. Written for business stakeholders, project sponsors, and product owners. Each section targets 700-1400 words with real code evidence.",
    sections: 10,
    dependsOn: [],
    generates: "Executive summary · Business objectives · Stakeholder requirements · Business rules · Risk summary",
  },
  {
    type: "frd",
    name: "Functional Requirements (FRD)",
    shortName: "FRD",
    useCase: "modernization",
    description: "Specifies the HOW from a functional perspective — every feature, screen, workflow, validation rule, and integration contract. Each functional requirement gets a unique ID, acceptance criteria, priority, and traceability to the code. Aimed at developers, QA, and business analysts.",
    sections: 10,
    dependsOn: [],
    generates: "Functional requirement IDs · UI/workflow specs · Data validation rules · Integration contracts · Traceability matrix",
  },
  {
    type: "migration_plan",
    name: "Migration Plan",
    shortName: "MIGRATION_PLAN",
    useCase: "modernization",
    description: "A phased, executable plan for migrating the legacy system to a modern platform. Includes strategy selection (Strangler Fig, Big Bang, Phased), a module dependency map showing migration order, data transformation rules, risk register with mitigations, and a rollback procedure for each phase.",
    sections: 10,
    dependsOn: [],
    generates: "Migration phases · Risk register · Module dependency order · Data migration rules · Rollback plan",
  },
  {
    type: "tdd",
    name: "Technical Design (TDD)",
    shortName: "TDD",
    useCase: "enhancement",
    description: "Defines the technical architecture and component design for the target system. Covers architecture patterns, component interfaces, data models, API contracts, security controls, non-functional requirements (SLAs), and deployment topology. Primary reference for development teams.",
    sections: 10,
    dependsOn: [],
    generates: "Architecture diagrams · Component specs · API contracts · Data models · Security architecture",
  },
  {
    type: "db_analysis",
    name: "Database Analysis & ER Diagrams",
    shortName: "DB_ANALYSIS",
    useCase: "enhancement",
    description: "Deep analysis of the data layer: every table, relationship, stored procedure, index, and query pattern. Identifies normalisation violations, missing indexes, N+1 query risks, and data quality issues. Produces actionable optimisation recommendations and a data migration strategy.",
    sections: 10,
    dependsOn: [],
    generates: "Schema inventory · ER model · SP catalogue · Index recommendations · Migration strategy",
  },
  {
    type: "user_stories",
    name: "User Stories",
    shortName: "USER_STORIES",
    useCase: "enhancement",
    description: "Agile-ready user stories derived from actual code behaviour. Organises features into epics, writes stories in Given/When/Then format with acceptance criteria, assigns story points (Fibonacci), and produces a prioritised backlog. Bridges product management and development teams.",
    sections: 8,
    dependsOn: [],
    generates: "Personas · Epics · User stories with AC · Story points · Prioritised backlog",
  },
  {
    type: "test_cases",
    name: "Test Cases",
    shortName: "TEST_CASES",
    useCase: "enhancement",
    description: "Comprehensive test suite covering functional, integration, boundary, negative, performance, and security scenarios — all derived from actual code logic. Each test case has ID, preconditions, steps, expected result, and priority. Includes a UAT acceptance checklist for business sign-off.",
    sections: 10,
    dependsOn: [],
    generates: "Functional tests · Edge cases · Integration tests · Performance scenarios · UAT checklist",
  },
];

const USE_CASE_META: Record<string, { label: string; color: string; border: string; bg: string }> = {
  modernization: { label: "Modernization & Code Replacement",  color: "text-cyan-400",   border: "border-cyan-500/30",   bg: "bg-cyan-500/5"   },
  enhancement:   { label: "Enhancement & Change Development",  color: "text-violet-400", border: "border-violet-500/30", bg: "bg-violet-500/5" },
};

const OPENAI_MODELS = [
  { value: "gpt-4o",       label: "GPT-4o (Recommended)" },
  { value: "gpt-4o-mini",  label: "GPT-4o Mini (Fast)" },
  { value: "gpt-4-turbo",  label: "GPT-4 Turbo" },
  { value: "gpt-4",        label: "GPT-4" },
];

const getJudgeScoreColor = (score: number) => {
  if (score >= 80) return "text-success border-success/30 bg-success/10";
  if (score >= 60) return "text-warning border-warning/30 bg-warning/10";
  return "text-destructive border-destructive/30 bg-destructive/10";
};
const getJudgeScoreLabel = (score: number) => {
  if (score >= 80) return "High Quality";
  if (score >= 60) return "Acceptable";
  return "Needs Review";
};

// ─── Artifact health dot ──────────────────────────────────────────────────────

const HealthDot = ({ analysis }: { analysis: Analysis }) => {
  const ageHours = (Date.now() - new Date(analysis.created_at).getTime()) / 3600000;
  const score = (analysis.quality_score ?? 0) * 100;
  const stale = ageHours > 168; // > 1 week
  const color = stale ? "bg-orange-400" : score >= 80 ? "bg-emerald-400" : score >= 60 ? "bg-amber-400" : "bg-red-400";
  const label = stale ? "Stale (>1 week old)" : score >= 80 ? "Healthy" : score >= 60 ? "Acceptable" : "Needs Review";
  return (
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger>
          <span className={`inline-block w-2 h-2 rounded-full ${color}`} />
        </TooltipTrigger>
        <TooltipContent>{label}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
};

// ─── SME Feedback Panel ───────────────────────────────────────────────────────

interface SmeFeedbackPanelProps {
  projectId: string;
  analysis: Analysis;
  onFeedbackSubmitted: () => void;
}

const SmeFeedbackPanel = ({ projectId, analysis, onFeedbackSubmitted }: SmeFeedbackPanelProps) => {
  const [feedback, setFeedback] = useState("");
  const [rating, setRating] = useState<number>(0);
  const [submitting, setSubmitting] = useState(false);
  const { toast } = useToast();

  const handleSubmit = async () => {
    if (!feedback.trim()) return;
    setSubmitting(true);
    try {
      await api.submitSmeFeedback(projectId, analysis.analysis_id, feedback.trim(), rating || undefined);
      toast({ title: "Feedback Submitted", description: "Your feedback will be used to improve the next generation." });
      setFeedback("");
      setRating(0);
      onFeedbackSubmitted();
    } catch {
      toast({ title: "Error", description: "Failed to submit feedback", variant: "destructive" });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mt-3 p-4 bg-muted/30 border border-border rounded-lg space-y-3">
      <p className="text-xs text-muted-foreground font-medium">
        Your feedback will be injected as context the next time this artifact is generated.
      </p>
      <div className="flex items-center gap-1">
        {[1, 2, 3, 4, 5].map((star) => (
          <button key={star} onClick={() => setRating(star)} type="button">
            <Star className={`w-4 h-4 transition-colors ${star <= rating ? "text-amber-400 fill-amber-400" : "text-muted-foreground"}`} />
          </button>
        ))}
        {rating > 0 && <span className="text-xs text-muted-foreground ml-1">{rating}/5</span>}
      </div>
      <Textarea
        placeholder="Add your expert feedback, corrections, or additional requirements…"
        value={feedback}
        onChange={(e) => setFeedback(e.target.value)}
        rows={3}
        className="text-sm resize-none"
      />
      <Button size="sm" onClick={handleSubmit} disabled={submitting || !feedback.trim()} className="gradient-primary text-primary-foreground">
        {submitting ? <Loader2 className="w-3 h-3 mr-1 animate-spin" /> : null}
        {submitting ? "Submitting…" : "Submit Feedback"}
      </Button>
    </div>
  );
};

// ─── Main Component ───────────────────────────────────────────────────────────

export const DeliverablesTab = ({ projectId, onRunningCountChange }: DeliverablesTabProps) => {
  const [analyses, setAnalyses]             = useState<Analysis[]>([]);
  const [loading, setLoading]               = useState(true);
  // Set of artifact types currently generating (allows multiple parallel)
  const [generating, setGenerating]         = useState<Set<string>>(new Set());
  // Map of artifact type → analysis id (for AgentWorkflowPanel)
  const [activeAnalysisIds, setActiveAnalysisIds]     = useState<Record<string, string>>({});
  const [activeArtifactNames, setActiveArtifactNames] = useState<Record<string, string>>({});
  const [progress, setProgress]             = useState<Record<string, AnalysisProgress>>({});
  const [feedbackOpen, setFeedbackOpen]     = useState<Record<string, boolean>>({});
  const [selectedModel, setSelectedModel]   = useState<Record<string, string>>({});
  // Quality Loop — off by default (single gpt-4o run is faster and reliable)
  const [qualityLoop, setQualityLoop]       = useState(false);
  const [maxRuns, setMaxRuns]               = useState(3);
  const [targetScore, setTargetScore]       = useState(85);
  const [exportingAll, setExportingAll]     = useState(false);
  // Documentation audience — business-friendly by default so BRD/FRD are readable
  // by all stakeholders; switch to "technical" for developer/architect detail.
  const [audience, setAudience]             = useState<"business" | "technical">("business");
  const progressIntervalRef = useRef<Record<string, NodeJS.Timeout>>({});
  // Stable ref to last-seen progress values — avoids re-renders when data hasn't changed
  const lastProgressRef = useRef<Record<string, string>>({});
  const { toast } = useToast();

  // Notify parent of running count whenever generating set changes
  useEffect(() => {
    onRunningCountChange?.(generating.size);
  }, [generating.size]);

  useEffect(() => {
    loadAnalyses();
    return () => { Object.values(progressIntervalRef.current).forEach(clearInterval); };
  }, [projectId]);

  const loadAnalyses = async () => {
    try {
      const data = await api.listAnalyses(projectId);
      // Only update analyses state if the data actually changed (avoids card flicker)
      setAnalyses((prev) => {
        const prevSig = prev.map(a => `${a.analysis_id}:${a.status}:${a.quality_score}`).join('|');
        const nextSig = data.map(a => `${a.analysis_id}:${a.status}:${a.quality_score}`).join('|');
        return prevSig === nextSig ? prev : data;
      });
      data.forEach((a) => {
        if (a.status === "in-progress") {
          // Verify the backend actually has live progress for this analysis before
          // adding it to the generating set.  Stale "in-progress" DB records from
          // a crashed/restarted server would otherwise permanently disable the
          // Regenerate button.
          api.getAnalysisProgress(a.analysis_id).then((prog) => {
            if (prog.status === "in-progress") {
              setGenerating((prev) => new Set(prev).add(a.analysis_type));
              startProgressPolling(a.analysis_id, a.analysis_type);
            }
            // If progress reports complete/failed, leave generating set alone
            // (startup cleanup in main.py will have updated the DB record).
          }).catch(() => {
            // Progress endpoint returned an error — treat as ghost/stale, skip.
          });
        }
      });
    } catch (err) {
      console.error("Error loading analyses:", err);
    } finally {
      setLoading(false);
    }
  };

  const startProgressPolling = (analysisId: string, analysisType: string) => {
    if (progressIntervalRef.current[analysisType]) clearInterval(progressIntervalRef.current[analysisType]);
    const poll = async () => {
      try {
        const data = await api.getAnalysisProgress(analysisId);
        // Only trigger re-render when something meaningful actually changed
        const fingerprint = `${data.status}|${data.percent_complete}|${data.message}`;
        if (lastProgressRef.current[analysisType] !== fingerprint) {
          lastProgressRef.current[analysisType] = fingerprint;
          setProgress((prev) => ({ ...prev, [analysisType]: data }));
        }
        if (["complete", "failed", "partial"].includes(data.status)) {
          clearInterval(progressIntervalRef.current[analysisType]);
          delete progressIntervalRef.current[analysisType];
          delete lastProgressRef.current[analysisType];
          setGenerating((prev) => { const next = new Set(prev); next.delete(analysisType); return next; });
          setActiveAnalysisIds((prev) => { const next = { ...prev }; delete next[analysisType]; return next; });
          loadAnalyses();
        }
      } catch (err) {
        console.error("Error polling progress:", err);
      }
    };
    poll();
    progressIntervalRef.current[analysisType] = setInterval(poll, 3000);
  };

  const handleGenerate = async (type: string, deliverableName: string) => {
    const model = selectedModel[type] || "gpt-4o";
    setGenerating((prev) => new Set(prev).add(type));
    try {
      const analysis = await api.runAnalysis(projectId, type, model, {
        quality_loop: qualityLoop,
        max_runs: qualityLoop ? maxRuns : 1,
        target_score: targetScore,
        audience,
      });
      setActiveAnalysisIds((prev) => ({ ...prev, [type]: analysis.analysis_id }));
      setActiveArtifactNames((prev) => ({ ...prev, [type]: deliverableName }));
      toast({ title: `${deliverableName} Started`, description: "Agents are collaborating — you can switch tabs freely." });
      startProgressPolling(analysis.analysis_id, type);
    } catch (error) {
      toast({ title: "Error", description: error instanceof Error ? error.message : "Failed to generate analysis", variant: "destructive" });
      setGenerating((prev) => { const next = new Set(prev); next.delete(type); return next; });
    }
  };

  const handleRegenerate = async (analysis: Analysis, deliverableName: string) => {
    const type = analysis.analysis_type;
    const model = selectedModel[type] || analysis.model || "gpt-4o";
    setGenerating((prev) => new Set(prev).add(type));
    try {
      const newAnalysis = await api.regenerateAnalysis(analysis.analysis_id, model, {
        qualityLoop,
        maxRuns: qualityLoop ? maxRuns : 1,
        targetScore,
        audience,
      });
      setActiveAnalysisIds((prev) => ({ ...prev, [type]: newAnalysis.analysis_id }));
      setActiveArtifactNames((prev) => ({ ...prev, [type]: deliverableName }));
      toast({ title: `${deliverableName} Regenerating`, description: "Includes your SME feedback — switch tabs freely." });
      startProgressPolling(newAnalysis.analysis_id, type);
    } catch (error) {
      toast({ title: "Error", description: error instanceof Error ? error.message : "Failed to regenerate", variant: "destructive" });
      setGenerating((prev) => { const next = new Set(prev); next.delete(type); return next; });
    }
  };

  const handleDownload = async (analysisId: string, format: "word" | "markdown" | "html") => {
    try {
      const { blob, filename } = await api.downloadAnalysis(analysisId, format);
      downloadFile(blob, filename);
    } catch (error) {
      toast({ title: "Error", description: String(error instanceof Error ? error.message : "Download failed"), variant: "destructive" });
    }
  };

  const handleExportAll = async () => {
    setExportingAll(true);
    try {
      const { blob, filename } = await api.exportPackage(projectId);
      downloadFile(blob, filename);
      toast({ title: "Export Complete", description: "All artifacts downloaded as ZIP." });
    } catch (error) {
      toast({ title: "Export Failed", description: String(error instanceof Error ? error.message : "Export failed"), variant: "destructive" });
    } finally {
      setExportingAll(false);
    }
  };

  const getAnalysisForType = (type: string) => analyses.find((a) => a.analysis_type === type);

  const getStatusColor = (status: string) => {
    switch (status) {
      case "complete":    return "bg-success/10 text-success";
      case "partial":     return "bg-warning/10 text-warning";
      case "in-progress": return "bg-primary/10 text-primary";
      case "failed":      return "bg-destructive/10 text-destructive";
      default:            return "bg-muted text-muted-foreground";
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case "complete":    return CheckCircle2;
      case "partial":     return FileText;
      case "in-progress": return RefreshCw;
      default:            return Clock;
    }
  };

  const completedCount = analyses.filter(a => a.status === "complete" || a.status === "partial").length;

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <Loader2 className="w-8 h-8 animate-spin text-primary" />
      </div>
    );
  }

  const useCaseGroups = Object.keys(USE_CASE_META) as Array<keyof typeof USE_CASE_META>;

  return (
    <div className="space-y-6">

      {/* ── Artifact independence notice ── */}
      <div className="flex items-start gap-3 px-4 py-3 rounded-xl border border-slate-700/50 bg-slate-800/30 text-xs text-slate-400">
        <Info className="w-4 h-4 text-slate-500 flex-shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-slate-300">All artifacts are independent.</span>
          {" "}Each document is generated directly from your indexed codebase — no artifact needs another to be generated first.
          Run them in any order. If you want deeper results, generate{" "}
          <span className="text-cyan-400">Reverse Engineering</span> first (it extracts business logic and architecture), then use{" "}
          <span className="text-cyan-400">SME Feedback</span> to guide subsequent generations.
          {" "}Each regeneration automatically carries forward your last submitted SME feedback as context.
        </div>
      </div>

      {/* ── Top toolbar ── */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        {/* Quality Loop toggle */}
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center gap-3 px-4 py-2.5 rounded-xl border border-slate-700 bg-slate-800/50">
            <Zap className={`w-4 h-4 ${qualityLoop ? "text-cyan-400" : "text-slate-500"}`} />
            <div>
              <Label htmlFor="quality-loop-toggle" className="text-sm font-medium text-slate-200 cursor-pointer">
                Quality Loop
              </Label>
              <p className="text-[11px] text-slate-500">{maxRuns} runs max · {targetScore}% target · auto-escalate model</p>
            </div>
            <Switch
              id="quality-loop-toggle"
              checked={qualityLoop}
              onCheckedChange={setQualityLoop}
              className="ml-2"
            />
            <TooltipProvider delayDuration={200}>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Info className="w-4 h-4 text-slate-500 hover:text-slate-300 cursor-help ml-1 transition-colors" />
                </TooltipTrigger>
                <TooltipContent side="bottom" className="max-w-sm text-xs leading-relaxed">
                  <p className="font-semibold mb-1">What is the Quality Loop?</p>
                  <p>Automatically reruns the AI pipeline up to {maxRuns} times, escalating to a more powerful model each run, until the LLM Judge scores the output ≥ {targetScore}/100. The best-scoring version is kept.</p>
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>
          </div>

          {/* Audience / documentation mode */}
          <div className="flex items-center gap-3 px-4 py-2.5 rounded-xl border border-slate-700 bg-slate-800/50">
            <Users className="w-4 h-4 text-violet-400" />
            <div className="mr-1">
              <p className="text-sm font-medium text-slate-200">Audience</p>
              <p className="text-[11px] text-slate-500">
                {audience === "business" ? "Plain, feature-focused — for all stakeholders" : "Detailed — for developers & architects"}
              </p>
            </div>
            <div className="flex rounded-lg overflow-hidden border border-slate-700 ml-auto">
              <button
                onClick={() => setAudience("business")}
                className={`px-3 py-1 text-xs transition-colors ${audience === "business" ? "bg-violet-500/20 text-violet-300 font-medium" : "text-slate-400 hover:text-slate-200"}`}
              >
                Business
              </button>
              <button
                onClick={() => setAudience("technical")}
                className={`px-3 py-1 text-xs transition-colors ${audience === "technical" ? "bg-violet-500/20 text-violet-300 font-medium" : "text-slate-400 hover:text-slate-200"}`}
              >
                Technical
              </button>
            </div>
          </div>

          {/* Quality Loop explanation banner */}
          {qualityLoop && (
            <div className="px-4 py-3 rounded-xl border border-cyan-500/20 bg-cyan-500/5 text-xs text-slate-400 space-y-2">
              <div className="flex items-center gap-2 text-cyan-400 font-medium">
                <Zap className="w-3.5 h-3.5" />
                How the Quality Loop works
              </div>
              <div className="grid grid-cols-5 gap-1 text-[10px]">
                {[
                  { run: "Run 1", note: "Fast baseline" },
                  { run: "Run 2", note: "Standard quality" },
                  { run: "Run 3", note: "Conservative" },
                  { run: "Run 4", note: "Chain-of-thought" },
                  { run: "Run 5", note: "Best-of synthesis" },
                ].map(({ run, note }) => (
                  <div key={run} className="flex flex-col items-center gap-0.5 px-2 py-1.5 rounded-lg bg-slate-800/60 border border-slate-700/50 text-center">
                    <span className="text-cyan-400 font-semibold">{run}</span>
                    <span className="text-slate-500">{note}</span>
                  </div>
                ))}
              </div>
              {/* Configurable controls */}
              <div className="flex flex-wrap items-center gap-4 pt-1">
                <div className="flex items-center gap-2">
                  <span className="text-[11px] text-slate-400 whitespace-nowrap">Max Runs</span>
                  <Select value={String(maxRuns)} onValueChange={(v) => setMaxRuns(Number(v))}>
                    <SelectTrigger className="h-7 w-16 text-xs bg-slate-800 border-slate-600 text-slate-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {[1, 2, 3, 4, 5].map((n) => (
                        <SelectItem key={n} value={String(n)} className="text-xs">{n}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] text-slate-400 whitespace-nowrap">Target Score</span>
                  <Select value={String(targetScore)} onValueChange={(v) => setTargetScore(Number(v))}>
                    <SelectTrigger className="h-7 w-20 text-xs bg-slate-800 border-slate-600 text-slate-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {[70, 75, 80, 85, 90, 95, 100].map((n) => (
                        <SelectItem key={n} value={String(n)} className="text-xs">{n} / 100</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-500">
                  <span>🏆 highest-scoring run is kept</span>
                  <span>📜 all runs saved in Version History</span>
                  <span>⚡ stops early if target reached</span>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Right: stats + export */}
        <div className="flex items-center gap-3">
          {completedCount > 0 && (
            <span className="text-xs text-slate-400">
              {completedCount}/{DELIVERABLE_TYPES.length} artifacts generated
            </span>
          )}
          <Button
            variant="outline"
            size="sm"
            className="gap-1.5 border-slate-700 text-slate-300 hover:text-white hover:bg-slate-700"
            onClick={handleExportAll}
            disabled={exportingAll || completedCount === 0}
          >
            {exportingAll ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Package className="w-3.5 h-3.5" />}
            Export All (.zip)
          </Button>
        </div>
      </div>


      {useCaseGroups.map((uc) => {
        const typesInGroup = DELIVERABLE_TYPES.filter(d => d.useCase === uc);
        return (
          <div key={uc}>
            <div className="space-y-4">
              {typesInGroup.map((deliverableType) => {
                const deliverable   = getAnalysisForType(deliverableType.type);
                const hasDeliverable = !!deliverable;
                const StatusIcon    = getStatusIcon(deliverable?.status || "pending");
                const currentProgress = progress[deliverableType.type];
                const isGenerating  = generating.has(deliverableType.type);
                const isFeedbackOpen = feedbackOpen[deliverableType.type] || false;

                const judgeScore: number | undefined =
                  deliverable?.result?.judge_score ??
                  deliverable?.quality_score ??
                  undefined;

                return (
                  <Card key={deliverableType.type} className="p-6 shadow-medium hover:shadow-strong transition-smooth">
                    <div className="flex items-start gap-4">
                      {/* Status icon */}
                      <div className={`w-12 h-12 rounded-lg flex items-center justify-center flex-shrink-0 ${getStatusColor(deliverable?.status || "pending")}`}>
                        <FileText className="w-6 h-6" />
                      </div>

                      <div className="flex-1 min-w-0">
                        {/* Header row */}
                        <div className="flex items-start justify-between gap-2 mb-2">
                          <div className="flex items-center gap-2">
                            <h4 className="font-semibold text-lg leading-tight">{deliverableType.name}</h4>
                            {deliverable && <HealthDot analysis={deliverable} />}
                          </div>
                          <div className="flex items-center gap-2 flex-shrink-0">
                            {judgeScore !== undefined && (
                              <Badge variant="outline" className={`text-xs font-semibold ${getJudgeScoreColor(judgeScore)}`}>
                                <ShieldCheck className="w-3 h-3 mr-1" />
                                {judgeScore}/100 — {getJudgeScoreLabel(judgeScore)}
                              </Badge>
                            )}
                            {hasDeliverable && (
                              <Badge className={getStatusColor(deliverable!.status)}>
                                <StatusIcon className="w-3 h-3 mr-1" />
                                {deliverable!.status}
                              </Badge>
                            )}
                          </div>
                        </div>

                        {/* Artifact description */}
                        <p className="text-xs text-muted-foreground leading-relaxed mb-1">
                          {deliverableType.description}
                        </p>

                        {/* Generates + sections meta */}
                        <div className="flex flex-wrap items-center gap-3 mb-3 text-[11px]">
                          <span className="text-slate-500">
                            <span className="text-slate-400 font-medium">Produces:</span> {deliverableType.generates}
                          </span>
                          <span className="text-slate-600">·</span>
                          <span className="text-slate-500">{deliverableType.sections} sections</span>
                          <span className="text-slate-600">·</span>
                          <span className="text-emerald-600 dark:text-emerald-400 font-medium">Independent — no prerequisites</span>
                        </div>

                        {/* Agent Workflow Panel — live during generation */}
                        {isGenerating && activeAnalysisIds[deliverableType.type] && (
                          <div className="mb-4 p-4 bg-card border border-border rounded-xl">
                            <AgentWorkflowPanel
                              projectId={projectId}
                              analysisId={activeAnalysisIds[deliverableType.type]}
                              artifactName={activeArtifactNames[deliverableType.type] || deliverableType.name}
                              onComplete={() => {
                                setGenerating((prev) => { const next = new Set(prev); next.delete(deliverableType.type); return next; });
                                setActiveAnalysisIds((prev) => { const next = { ...prev }; delete next[deliverableType.type]; return next; });
                                loadAnalyses();
                              }}
                            />
                          </div>
                        )}

                        {/* Legacy progress fallback */}
                        {isGenerating && !activeAnalysisIds[deliverableType.type] && currentProgress && (
                          <div className="mb-4 p-3 bg-muted/50 rounded-lg">
                            <div className="flex items-center justify-between mb-2">
                              <span className="text-sm font-medium">{currentProgress.message}</span>
                              <div className="flex items-center gap-3">
                                {currentProgress.eta_seconds && currentProgress.eta_seconds > 0 && (
                                  <span className="text-sm text-muted-foreground flex items-center gap-1">
                                    <Clock className="w-3 h-3" />~{formatEta(currentProgress.eta_seconds)} remaining
                                  </span>
                                )}
                                <span className="text-sm text-muted-foreground">
                                  Step {currentProgress.current_step} of {currentProgress.total_steps}
                                </span>
                              </div>
                            </div>
                            <Progress value={currentProgress.percent_complete} className="h-2" />
                          </div>
                        )}

                        {/* Partial warning */}
                        {deliverable?.status === "partial" && !isGenerating && (
                          <div className="mb-3 p-3 bg-warning/10 border border-warning/20 rounded-lg text-sm">
                            <p className="font-medium text-warning">Partial Document Available</p>
                            <p className="text-xs text-muted-foreground mt-1">
                              Some sections were generated before an error occurred. Download or regenerate.
                            </p>
                          </div>
                        )}

                        {/* Metadata row */}
                        {hasDeliverable && !isGenerating && (
                          <div className="flex items-center gap-4 text-sm text-muted-foreground mb-3">
                            <div className="flex items-center gap-1">
                              <Clock className="w-3 h-3" />
                              {new Date(deliverable!.created_at).toLocaleString()}
                            </div>
                            {deliverable!.cost && (
                              <div className="flex items-center gap-1">
                                <DollarSign className="w-3 h-3" />
                                ${deliverable!.cost.toFixed(2)} ({deliverable!.token_count?.toLocaleString()} tokens)
                              </div>
                            )}
                            {deliverable!.model && (
                              <Badge variant="outline" className="text-xs">{deliverable!.model}</Badge>
                            )}
                          </div>
                        )}

                        {/* Action row */}
                        <div className="flex items-center gap-2 flex-wrap">
                          {/* Model selector */}
                          <Select
                            value={selectedModel[deliverableType.type] || "gpt-4o"}
                            onValueChange={(v) => setSelectedModel((prev) => ({ ...prev, [deliverableType.type]: v }))}
                            disabled={isGenerating}
                          >
                            <SelectTrigger className="w-48 h-8 text-xs">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              {OPENAI_MODELS.map((m) => (
                                <SelectItem key={m.value} value={m.value} className="text-xs">{m.label}</SelectItem>
                              ))}
                            </SelectContent>
                          </Select>

                          {!hasDeliverable ? (
                            <Button
                              className="gradient-primary text-primary-foreground h-8 text-xs gap-1"
                              onClick={() => handleGenerate(deliverableType.type, deliverableType.name)}
                              disabled={isGenerating}
                            >
                              {isGenerating ? <Loader2 className="w-3 h-3 animate-spin" /> : <Play className="w-3 h-3" />}
                              {isGenerating ? "Generating…" : qualityLoop ? "Generate (Loop)" : "Generate"}
                            </Button>
                          ) : (
                            <>
                              <Button variant="outline" size="sm" className="h-8 text-xs"
                                onClick={() => handleDownload(deliverable!.analysis_id, "word")} disabled={isGenerating}>
                                <Download className="w-3 h-3 mr-1" />Word
                              </Button>
                              <Button variant="outline" size="sm" className="h-8 text-xs"
                                onClick={() => handleDownload(deliverable!.analysis_id, "markdown")} disabled={isGenerating}>
                                <Download className="w-3 h-3 mr-1" />Markdown
                              </Button>
                              <Button variant="outline" size="sm" className="h-8 text-xs"
                                onClick={() => handleDownload(deliverable!.analysis_id, "html")} disabled={isGenerating}>
                                <Download className="w-3 h-3 mr-1" />HTML
                              </Button>
                              <Button variant="outline" size="sm" className="h-8 text-xs"
                                onClick={() => handleRegenerate(deliverable!, deliverableType.name)} disabled={isGenerating}>
                                {isGenerating ? <Loader2 className="w-3 h-3 mr-1 animate-spin" /> : <RefreshCw className="w-3 h-3 mr-1" />}
                                {isGenerating ? "Regenerating…" : "Regenerate"}
                              </Button>

                              {/* Version History */}
                              <VersionHistoryPanel
                                analysisId={deliverable!.analysis_id}
                                analysisType={deliverableType.shortName}
                                onRollback={loadAnalyses}
                              />

                              {/* SME Feedback toggle */}
                              <Button
                                variant="ghost" size="sm"
                                className={`h-8 text-xs gap-1 ${isFeedbackOpen ? "text-primary" : "text-muted-foreground"}`}
                                onClick={() => setFeedbackOpen((prev) => ({ ...prev, [deliverableType.type]: !prev[deliverableType.type] }))}
                              >
                                <MessageSquare className="w-3 h-3" />
                                SME Feedback
                                {isFeedbackOpen ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                              </Button>
                            </>
                          )}
                        </div>

                        {/* SME Feedback Panel */}
                        {isFeedbackOpen && hasDeliverable && (
                          <SmeFeedbackPanel
                            projectId={projectId}
                            analysis={deliverable!}
                            onFeedbackSubmitted={() => setFeedbackOpen((prev) => ({ ...prev, [deliverableType.type]: false }))}
                          />
                        )}
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
};
