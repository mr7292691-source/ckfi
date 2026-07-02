import { useState, useEffect } from "react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Loader2, Bot, Play, Download, RefreshCw, Wand2, ExternalLink } from "lucide-react";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { agentStudioApi, AgentRun, downloadFile } from "@/lib/api";
import { RunAgentModal } from "@/components/agent-studio/RunAgentModal";
import { useToast } from "@/hooks/use-toast";
import { useNavigate } from "react-router-dom";

interface AgentRunsTabProps {
  projectId: string;
}

function ScoreBadge({ score }: { score?: number }) {
  if (score === undefined || score === null) return <Badge variant="secondary">–</Badge>;
  const color = score >= 90 ? "bg-green-500/20 text-green-400 border-green-500/30"
    : score >= 70 ? "bg-amber-500/20 text-amber-400 border-amber-500/30"
    : "bg-red-500/20 text-red-400 border-red-500/30";
  return <Badge variant="outline" className={color}>{score.toFixed(0)}/100</Badge>;
}

function StatusBadge({ status }: { status?: string }) {
  const map: Record<string, string> = {
    complete: "bg-green-500/20 text-green-400 border-green-500/30",
    partial: "bg-amber-500/20 text-amber-400 border-amber-500/30",
    failed: "bg-red-500/20 text-red-400 border-red-500/30",
    "in-progress": "bg-blue-500/20 text-blue-400 border-blue-500/30",
  };
  return (
    <Badge variant="outline" className={map[status || ""] || "bg-muted text-muted-foreground"}>
      {status || "unknown"}
    </Badge>
  );
}

export function AgentRunsTab({ projectId }: AgentRunsTabProps) {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [runModalOpen, setRunModalOpen] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);

  const fetchRuns = async () => {
    setLoading(true);
    try {
      const data = await agentStudioApi.getProjectRuns(projectId);
      setRuns(data);
    } catch (err: any) {
      toast({ title: "Failed to load agent runs", description: err.message, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchRuns(); }, [projectId]);

  const handleDownload = async (run: AgentRun, format: "word" | "markdown" | "html") => {
    setDownloading(run.id + format);
    try {
      const blob = await agentStudioApi.downloadRun(run.analysis_id, format);
      const ext = format === "word" ? "docx" : format === "markdown" ? "md" : "html";
      const name = `${(run.agent_name || "Agent").replace(/\s+/g, "_")}_${format}_${new Date().toISOString().slice(0, 10)}.${ext}`;
      downloadFile(blob, name);
    } catch (err: any) {
      toast({ title: "Download failed", description: err.message, variant: "destructive" });
    } finally {
      setDownloading(null);
    }
  };

  const formatDate = (d: string) => new Date(d).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold">Custom Agent Runs</h3>
          <p className="text-sm text-muted-foreground">Results from your Agent Studio agents</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={fetchRuns} className="gap-1">
            <RefreshCw className="w-3.5 h-3.5" />Refresh
          </Button>
          <Button size="sm" onClick={() => setRunModalOpen(true)} className="gap-1">
            <Play className="w-3.5 h-3.5" />Run Agent
          </Button>
        </div>
      </div>

      {runs.length === 0 ? (
        <Card className="p-12 text-center space-y-4">
          <div className="w-16 h-16 rounded-2xl bg-violet-500/10 flex items-center justify-center mx-auto">
            <Bot className="w-8 h-8 text-violet-400" />
          </div>
          <div>
            <p className="font-medium">No agent runs yet</p>
            <p className="text-sm text-muted-foreground mt-1">
              Run a custom agent from the Agent Studio to see results here.
            </p>
          </div>
          <div className="flex gap-2 justify-center">
            <Button size="sm" onClick={() => setRunModalOpen(true)} className="gap-2">
              <Play className="w-4 h-4" />Run an Agent
            </Button>
            <Button size="sm" variant="outline" onClick={() => navigate("/agent-studio")} className="gap-2">
              <Wand2 className="w-4 h-4" />Browse Agent Studio
            </Button>
          </div>
        </Card>
      ) : (
        <div className="space-y-3">
          {runs.map(run => (
            <Card key={run.id} className="p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-3 flex-1 min-w-0">
                  <div className="w-9 h-9 rounded-lg bg-violet-500/10 flex items-center justify-center shrink-0 mt-0.5">
                    <Bot className="w-4 h-4 text-violet-400" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-medium text-sm">{run.agent_name || "Custom Agent"}</span>
                      <StatusBadge status={run.analysis_status} />
                      {run.judge_score !== undefined && run.judge_score !== null && (
                        <ScoreBadge score={run.judge_score} />
                      )}
                    </div>
                    {run.agent_description && (
                      <p className="text-xs text-muted-foreground mt-0.5 line-clamp-1">{run.agent_description}</p>
                    )}
                    <div className="flex items-center gap-3 mt-1 text-xs text-muted-foreground">
                      <span>{formatDate(run.created_at)}</span>
                      {run.model_used && <><span>·</span><span>{run.model_used}</span></>}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-1 shrink-0">
                  {(run.analysis_status === "complete" || run.analysis_status === "partial") && (
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="outline" size="sm" className="gap-1.5 h-8"
                          disabled={downloading === run.id + "word" || downloading === run.id + "markdown" || downloading === run.id + "html"}>
                          {downloading?.startsWith(run.id)
                            ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            : <Download className="w-3.5 h-3.5" />}
                          Download
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onClick={() => handleDownload(run, "word")}>Word (.docx)</DropdownMenuItem>
                        <DropdownMenuItem onClick={() => handleDownload(run, "markdown")}>Markdown (.md)</DropdownMenuItem>
                        <DropdownMenuItem onClick={() => handleDownload(run, "html")}>HTML (.html)</DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      <RunAgentModal
        agent={null}
        open={runModalOpen}
        onClose={() => { setRunModalOpen(false); fetchRuns(); }}
        preselectedProjectId={projectId}
      />
    </div>
  );
}
