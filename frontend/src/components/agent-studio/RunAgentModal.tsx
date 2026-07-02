import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Loader2, Play, ExternalLink, Bot } from "lucide-react";
import { api, agentStudioApi, getAvailableModels, ModelOption, CustomAgent, Project } from "@/lib/api";
import { AgentWorkflowPanel } from "@/components/projects/detail/AgentWorkflowPanel";
import { useToast } from "@/hooks/use-toast";
import { useNavigate } from "react-router-dom";

interface RunAgentModalProps {
  agent: CustomAgent | null;
  open: boolean;
  onClose: () => void;
  preselectedProjectId?: string;
}

export function RunAgentModal({ agent, open, onClose, preselectedProjectId }: RunAgentModalProps) {
  const { toast } = useToast();
  const navigate = useNavigate();

  const [models, setModels] = useState<ModelOption[]>([]);
  const [modelsLoading, setModelsLoading] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState(preselectedProjectId || "");
  const [model, setModel] = useState("");
  const [temperature, setTemperature] = useState(0.2);
  const [maxTokens, setMaxTokens] = useState(4000);
  const [allowedTools, setAllowedTools] = useState<string[]>([]);
  const [taskQuery, setTaskQuery] = useState("");
  const [qualityLoop, setQualityLoop] = useState(false);
  const [targetScore, setTargetScore] = useState(90);
  const [audience, setAudience] = useState<"business" | "technical">("business");
  const [launching, setLaunching] = useState(false);
  const [analysisId, setAnalysisId] = useState<string | null>(null);
  const [projectIdForStream, setProjectIdForStream] = useState<string>("");

  useEffect(() => {
    if (open) {
      api.listProjects().then(list => setProjects(list.filter(p => p.status === "ready")));
      if (preselectedProjectId) setSelectedProjectId(preselectedProjectId);
      setModelsLoading(true);
      getAvailableModels().then(list => {
        setModels(list);
        if (list.length > 0 && !agent) setModel(list[0].value);
      }).finally(() => setModelsLoading(false));
    }
  }, [open, preselectedProjectId]);

  useEffect(() => {
    if (agent) {
      setModel(agent.model || (models.length > 0 ? models[0].value : ""));
      setTemperature(agent.temperature ?? 0.2);
      setMaxTokens(agent.max_tokens ?? 4000);
      setAllowedTools(agent.allowed_tools || []);
    }
  }, [agent]);

  const handleRun = async () => {
    if (!agent || !selectedProjectId) {
      toast({ title: "Select a project first", variant: "destructive" });
      return;
    }
    setLaunching(true);
    try {
      const result = await agentStudioApi.runAgent(
        agent.id,
        selectedProjectId,
        model,
        {
          quality_loop: qualityLoop,
          target_score: targetScore,
          max_runs: 5,
          audience,
        },
        temperature,
        maxTokens,
        allowedTools.length ? allowedTools : undefined,
        taskQuery || undefined,
      );
      setAnalysisId(result.analysis_id);
      setProjectIdForStream(selectedProjectId);
      toast({ title: `${agent.name} started`, description: "Watch the agents work in real time below." });
    } catch (err: any) {
      toast({ title: "Failed to start", description: err.message, variant: "destructive" });
    } finally {
      setLaunching(false);
    }
  };

  const handleClose = () => {
    setAnalysisId(null);
    setProjectIdForStream("");
    onClose();
  };

  const goToProject = () => {
    if (projectIdForStream) {
      navigate(`/projects/${projectIdForStream}?tab=agent-runs`);
      handleClose();
    }
  };

  return (
    <Dialog open={open} onOpenChange={v => !v && handleClose()}>
      <DialogContent className="max-w-4xl max-h-[90vh] overflow-y-auto overflow-x-hidden">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Bot className="w-5 h-5 text-violet-400" />
            Run: {agent?.name}
          </DialogTitle>
        </DialogHeader>

        {!analysisId ? (
          <div className="space-y-5">
            {/* Project selector */}
            <div>
              <Label className="text-sm font-medium mb-2 block">Select Project</Label>
              {projects.length === 0 ? (
                <p className="text-sm text-muted-foreground">No ready projects found. Index a project first.</p>
              ) : (
                <Select value={selectedProjectId} onValueChange={setSelectedProjectId}>
                  <SelectTrigger>
                    <SelectValue placeholder="Choose a project…" />
                  </SelectTrigger>
                  <SelectContent>
                    {projects.map(p => (
                      <SelectItem key={p.id} value={p.id}>
                        <span className="font-medium">{p.name}</span>
                        {p.domain && <span className="text-muted-foreground ml-2 text-xs">{p.domain}</span>}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            </div>

            {/* Model */}
            <div>
              <Label className="text-sm font-medium mb-2 block">Model</Label>
              <Select value={model} onValueChange={setModel} disabled={modelsLoading}>
                <SelectTrigger>
                  <SelectValue placeholder="Select model…" />
                </SelectTrigger>
                <SelectContent>
                  {modelsLoading
                    ? <SelectItem value="__loading__" disabled>Loading models…</SelectItem>
                    : models.map(m => <SelectItem key={m.value} value={m.value}>{m.label}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>

            <div className="grid gap-4 md:grid-cols-3">
              <div>
                <Label className="text-sm font-medium mb-2 block">Temperature</Label>
                <Input
                  type="number"
                  min={0}
                  max={1}
                  step={0.05}
                  value={temperature}
                  onChange={e => setTemperature(Number(e.target.value))}
                  className="h-10 text-sm"
                />
              </div>
              <div>
                <Label className="text-sm font-medium mb-2 block">Max tokens</Label>
                <Input
                  type="number"
                  min={256}
                  max={16000}
                  step={100}
                  value={maxTokens}
                  onChange={e => setMaxTokens(Number(e.target.value))}
                  className="h-10 text-sm"
                />
              </div>
              <div className="md:col-span-1">
                <Label className="text-sm font-medium mb-2 block">Task query <span className="text-muted-foreground text-xs">optional</span></Label>
                <Input
                  value={taskQuery}
                  onChange={e => setTaskQuery(e.target.value)}
                  placeholder="e.g. Summarize risk findings for leadership"
                  className="h-10 text-sm"
                />
              </div>
            </div>

            <div className="mt-4">
              <Label className="text-sm font-medium mb-2 block">Allowed tools <span className="text-muted-foreground text-xs">optional</span></Label>
              <Input
                value={allowedTools.join(", ")}
                onChange={e => setAllowedTools(e.target.value.split(",").map(tool => tool.trim()).filter(Boolean))}
                placeholder="tool_a, tool_b"
                className="h-10 text-sm"
              />
              <p className="text-xs text-muted-foreground mt-1">Comma-separated tool names to enable for this run.</p>
            </div>

            {/* Audience / documentation mode */}
            <div className="flex items-center justify-between p-4 bg-muted/30 rounded-lg">
              <div>
                <p className="text-sm font-medium">Audience</p>
                <p className="text-xs text-muted-foreground">
                  {audience === "business" ? "Plain, feature-focused — for all stakeholders" : "Detailed — for developers & architects"}
                </p>
              </div>
              <div className="flex rounded-lg overflow-hidden border">
                <button type="button" onClick={() => setAudience("business")}
                  className={`px-3 py-1.5 text-xs transition-colors ${audience === "business" ? "bg-violet-500/20 text-violet-300 font-medium" : "text-muted-foreground hover:text-foreground"}`}>
                  Business
                </button>
                <button type="button" onClick={() => setAudience("technical")}
                  className={`px-3 py-1.5 text-xs transition-colors ${audience === "technical" ? "bg-violet-500/20 text-violet-300 font-medium" : "text-muted-foreground hover:text-foreground"}`}>
                  Technical
                </button>
              </div>
            </div>

            {/* Quality loop */}
            <div className="flex items-center justify-between p-4 bg-muted/30 rounded-lg">
              <div>
                <p className="text-sm font-medium">Quality Loop</p>
                <p className="text-xs text-muted-foreground">Run up to 5 iterations until score ≥ {targetScore}%</p>
              </div>
              <Switch checked={qualityLoop} onCheckedChange={setQualityLoop} />
            </div>

            {/* Agent summary */}
            {agent && (
              <div className="bg-violet-500/5 border border-violet-500/20 rounded-lg p-4 text-sm space-y-1">
                <p className="font-medium text-violet-400 mb-2">{agent.name}</p>
                <p className="text-muted-foreground text-xs">{agent.objective}</p>
                <div className="flex gap-4 mt-2 text-xs text-muted-foreground">
                  <span>{agent.sections.length} output sections</span>
                  <span>{agent.rag_keywords.length} RAG keywords</span>
                </div>
              </div>
            )}

            <Button
              className="w-full gap-2"
              disabled={!selectedProjectId || launching}
              onClick={handleRun}
            >
              {launching
                ? <><Loader2 className="w-4 h-4 animate-spin" />Starting…</>
                : <><Play className="w-4 h-4" />Run Agent</>
              }
            </Button>
          </div>
        ) : (
          <div className="space-y-4 min-w-0">
            <AgentWorkflowPanel
              projectId={projectIdForStream}
              analysisId={analysisId}
              artifactName={agent?.name}
              pipelineShape={agent?.pipeline_shape}
              customSteps={agent?.pipeline_steps?.map(s => ({ name: s.name, icon: s.icon, role: s.role }))}
            />
            <div className="flex gap-2">
              <Button variant="outline" onClick={handleClose} className="flex-1">Close</Button>
              <Button onClick={goToProject} className="flex-1 gap-2">
                <ExternalLink className="w-4 h-4" />View in Project
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
