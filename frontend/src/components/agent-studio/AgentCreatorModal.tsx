import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Loader2, Wand2, ChevronDown, ChevronUp, Plus, X, ArrowLeft, Save, ArrowRight, Pencil } from "lucide-react";
import { agentStudioApi, getAvailableModels, ModelOption, CustomAgent, CustomAgentDraft, PipelineStep } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

interface AgentCreatorModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (agent: CustomAgent) => void;
  prefill?: CustomAgent | null;
}

export function AgentCreatorModal({ open, onClose, onSaved, prefill }: AgentCreatorModalProps) {
  const { toast } = useToast();

  const [models, setModels] = useState<ModelOption[]>([]);
  const [modelsLoading, setModelsLoading] = useState(false);

  useEffect(() => {
    if (open) {
      setModelsLoading(true);
      getAvailableModels().then(list => {
        setModels(list);
        if (list.length > 0 && !prefill) setModel(list[0].value);
      }).finally(() => setModelsLoading(false));
    }
  }, [open]);

  // Step 1 state
  const [objective, setObjective] = useState(prefill?.objective || "");
  const [model, setModel] = useState(prefill ? (prefill.model || "") : "");
  const [generating, setGenerating] = useState(false);

  // Step 2 state
  const [draft, setDraft] = useState<CustomAgentDraft | null>(
    prefill ? {
      system_prompt: prefill.system_prompt,
      sections: prefill.sections,
      specialist_prompt: prefill.specialist_prompt,
      judge_criteria: prefill.judge_criteria || "",
      rag_keywords: prefill.rag_keywords,
      rag_strategy: prefill.rag_strategy,
      pipeline_shape: prefill.pipeline_shape || "dynamic",
      pipeline_steps: prefill.pipeline_steps || [],
      generation_model: prefill.model || "",
      objective: prefill.objective,
    } : null
  );
  const [editedSteps, setEditedSteps] = useState<PipelineStep[]>(prefill?.pipeline_steps || []);
  const [editedSections, setEditedSections] = useState<string[]>(prefill?.sections || []);
  const [editedSystemPrompt, setEditedSystemPrompt] = useState(prefill?.system_prompt || "");
  const [editedKeywords, setEditedKeywords] = useState<string[]>(prefill?.rag_keywords || []);
  const [newKeyword, setNewKeyword] = useState("");
  const [newSection, setNewSection] = useState("");
  const [expandedStep, setExpandedStep] = useState<number | null>(null);
  const [showWriter, setShowWriter] = useState(false);

  // Step 3 state
  const [step, setStep] = useState<1 | 2 | 3>(prefill ? 2 : 1);
  const [agentName, setAgentName] = useState(prefill?.name || "");
  const [agentDesc, setAgentDesc] = useState(prefill?.description || "");
  const [isShared, setIsShared] = useState(prefill?.is_shared || false);
  const [modelConfig, setModelConfig] = useState(prefill?.model || "");
  const [temperature, setTemperature] = useState(prefill?.temperature ?? 0.2);
  const [maxTokens, setMaxTokens] = useState(prefill?.max_tokens ?? 4000);
  const [allowedTools, setAllowedTools] = useState<string[]>(prefill?.allowed_tools || []);
  const [status, setStatus] = useState(prefill?.status || "active");
  const [saving, setSaving] = useState(false);

  const handleGenerate = async () => {
    if (objective.trim().length < 10) {
      toast({ title: "Objective too short", description: "Describe what the agent should produce (at least 10 characters).", variant: "destructive" });
      return;
    }
    setGenerating(true);
    try {
      const result = await agentStudioApi.generatePrompt(objective.trim(), model);
      setDraft(result);
      setEditedSteps(result.pipeline_steps || []);
      setEditedSections(result.sections);
      setEditedSystemPrompt(result.system_prompt);
      setEditedKeywords(result.rag_keywords);
      if (!agentName) {
        const suggested = (result.agent_name || "").trim();
        setAgentName(suggested || objective.trim().split("\n")[0].substring(0, 60));
      }
      if (!agentDesc && result.agent_description) {
        setAgentDesc(result.agent_description.trim());
      }
      setStep(2);
    } catch (err: any) {
      toast({ title: "Generation failed", description: err.message, variant: "destructive" });
    } finally {
      setGenerating(false);
    }
  };

  const handleSave = async () => {
    if (!agentName.trim()) {
      toast({ title: "Name required", variant: "destructive" });
      return;
    }
    setSaving(true);
    try {
      let saved: CustomAgent;
      const payload = {
        name: agentName.trim(),
        description: agentDesc.trim() || undefined,
        objective: objective.trim() || (draft?.objective ?? ""),
        system_prompt: editedSystemPrompt,
        sections: editedSections,
        specialist_prompt: draft?.specialist_prompt || "",
        rag_keywords: editedKeywords,
        rag_strategy: draft?.rag_strategy || "hybrid",
        pipeline_shape: "dynamic",
        pipeline_steps: editedSteps,
        allowed_tools: allowedTools,
        model: modelConfig,
        temperature,
        max_tokens: maxTokens,
        status,
        is_shared: isShared,
      };
      if (prefill && !prefill.is_template) {
        saved = await agentStudioApi.updateAgent(prefill.id, payload);
      } else {
        saved = await agentStudioApi.saveAgent(payload);
      }
      toast({ title: "Agent saved!", description: `"${saved.name}" is ready to use.` });
      onSaved(saved);
      onClose();
    } catch (err: any) {
      toast({ title: "Save failed", description: err.message, variant: "destructive" });
    } finally {
      setSaving(false);
    }
  };

  const updateStep = (idx: number, field: keyof PipelineStep, value: string) => {
    setEditedSteps(steps => steps.map((s, i) => i === idx ? { ...s, [field]: value } : s));
  };

  const removeStep = (idx: number) => setEditedSteps(steps => steps.filter((_, i) => i !== idx));

  const addStep = () => {
    setEditedSteps(steps => [...steps, { name: "New Agent", icon: "🤖", role: "", system_prompt: "", task: "" }]);
    setExpandedStep(editedSteps.length);
  };

  const removeSection = (idx: number) => setEditedSections(s => s.filter((_, i) => i !== idx));
  const addSection = () => {
    if (newSection.trim()) { setEditedSections(s => [...s, newSection.trim()]); setNewSection(""); }
  };
  const removeKeyword = (kw: string) => setEditedKeywords(k => k.filter(x => x !== kw));
  const addKeyword = () => {
    if (newKeyword.trim() && !editedKeywords.includes(newKeyword.trim())) {
      setEditedKeywords(k => [...k, newKeyword.trim()]); setNewKeyword("");
    }
  };

  return (
    <Dialog open={open} onOpenChange={v => !v && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Wand2 className="w-5 h-5 text-violet-400" />
            {prefill ? "Edit Agent" : "Create New Agent"}
          </DialogTitle>
        </DialogHeader>

        {/* Step indicators */}
        <div className="flex items-center gap-2 text-sm mb-2">
          {[1, 2, 3].map(s => (
            <div key={s} className="flex items-center gap-1">
              <div className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold ${step >= s ? "bg-violet-600 text-white" : "bg-muted text-muted-foreground"}`}>{s}</div>
              <span className={step === s ? "text-foreground font-medium" : "text-muted-foreground"}>
                {s === 1 ? "Objective" : s === 2 ? "Review Pipeline" : "Save"}
              </span>
              {s < 3 && <span className="text-muted-foreground mx-1">›</span>}
            </div>
          ))}
        </div>

        {/* ── Step 1: Objective ── */}
        {step === 1 && (
          <div className="space-y-4">
            <div>
              <Label className="text-sm font-medium mb-2 block">What should this agent do?</Label>
              <Textarea
                placeholder="e.g. Upload meeting transcripts and summarise into decisions, action items, and follow-ups&#10;e.g. Perform a security vulnerability assessment covering OWASP Top 10&#10;e.g. Create a data dictionary from the database schema"
                value={objective}
                onChange={e => setObjective(e.target.value)}
                rows={5}
                className="resize-none"
              />
              <p className="text-xs text-muted-foreground mt-1">
                The AI architect will design a custom pipeline of agents — the right number and type for your objective.
              </p>
            </div>
            <div className="flex items-center gap-3">
              <div className="flex-1">
                <Label className="text-sm mb-1 block">Generation model</Label>
                <Select value={model} onValueChange={setModel} disabled={modelsLoading}>
                  <SelectTrigger><SelectValue placeholder="Select model…" /></SelectTrigger>
                  <SelectContent>
                    {modelsLoading
                      ? <SelectItem value="__loading__" disabled>Loading models…</SelectItem>
                      : models.map(m => <SelectItem key={m.value} value={m.value}>{m.label}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div className="pt-5">
                <Button onClick={handleGenerate} disabled={generating || objective.trim().length < 10} className="gap-2">
                  {generating
                    ? <><Loader2 className="w-4 h-4 animate-spin" />Designing pipeline…</>
                    : <><Wand2 className="w-4 h-4" />Design Agent</>}
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* ── Step 2: Review Pipeline ── */}
        {step === 2 && draft && (
          <div className="space-y-5">

            {/* Pipeline Steps */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <Label className="text-sm font-medium">
                  Agent Pipeline <Badge variant="secondary">{editedSteps.length} agents</Badge>
                </Label>
                <Button size="sm" variant="outline" className="gap-1 h-7 text-xs" onClick={addStep}>
                  <Plus className="w-3 h-3" />Add Agent
                </Button>
              </div>

              {/* Pipeline flow */}
              <div className="flex items-center gap-1.5 flex-wrap mb-3 bg-muted/20 rounded-lg p-3">
                {editedSteps.map((s, i) => (
                  <span key={i} className="flex items-center gap-1.5">
                    <span className="inline-flex items-center gap-1 text-xs bg-background border rounded px-2 py-1">
                      <span>{s.icon || "🤖"}</span>
                      <span className="font-medium">{s.name}</span>
                    </span>
                    <ArrowRight className="w-3 h-3 text-muted-foreground/50 shrink-0" />
                  </span>
                ))}
                <span className="inline-flex items-center gap-1 text-xs bg-violet-500/10 border border-violet-500/30 rounded px-2 py-1 text-violet-400 font-medium">
                  ✍️ Document Writer
                </span>
              </div>

              {/* Editable steps */}
              <div className="space-y-2">
                {editedSteps.map((s, idx) => (
                  <div key={idx} className="border rounded-lg overflow-hidden">
                    <div
                      className="flex items-center gap-2 px-3 py-2 cursor-pointer hover:bg-muted/30"
                      onClick={() => setExpandedStep(expandedStep === idx ? null : idx)}
                    >
                      <span className="text-base">{s.icon || "🤖"}</span>
                      <span className="font-medium text-sm flex-1">{s.name}</span>
                      <span className="text-xs text-muted-foreground line-clamp-1 flex-1 hidden sm:block">{s.role}</span>
                      <div className="flex items-center gap-1">
                        <Button variant="ghost" size="icon" className="h-6 w-6"
                          onClick={e => { e.stopPropagation(); removeStep(idx); }}>
                          <X className="w-3 h-3" />
                        </Button>
                        {expandedStep === idx ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                      </div>
                    </div>
                    {expandedStep === idx && (
                      <div className="px-3 pb-3 space-y-2 border-t bg-muted/10">
                        <div className="grid grid-cols-2 gap-2 pt-2">
                          <div>
                            <Label className="text-xs mb-1 block">Name</Label>
                            <Input value={s.name} onChange={e => updateStep(idx, "name", e.target.value)} className="h-7 text-sm" />
                          </div>
                          <div>
                            <Label className="text-xs mb-1 block">Icon (emoji)</Label>
                            <Input value={s.icon} onChange={e => updateStep(idx, "icon", e.target.value)} className="h-7 text-sm" />
                          </div>
                        </div>
                        <div>
                          <Label className="text-xs mb-1 block">Role (one line)</Label>
                          <Input value={s.role} onChange={e => updateStep(idx, "role", e.target.value)} className="h-7 text-sm" placeholder="e.g. Extracts security vulnerabilities from code" />
                        </div>
                        <div>
                          <Label className="text-xs mb-1 block">Expert Persona (system prompt)</Label>
                          <Textarea value={s.system_prompt} onChange={e => updateStep(idx, "system_prompt", e.target.value)} rows={3} className="resize-none text-xs" />
                        </div>
                        <div>
                          <Label className="text-xs mb-1 block">Task Instructions</Label>
                          <Textarea value={s.task} onChange={e => updateStep(idx, "task", e.target.value)} rows={4} className="resize-none text-xs" placeholder="What should this agent specifically do with the knowledge base content?" />
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>

            {/* Document Writer persona */}
            <div>
              <button className="flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground w-full" onClick={() => setShowWriter(!showWriter)}>
                {showWriter ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                ✍️ Document Writer Persona <span className="text-xs">(synthesises agent outputs into final document)</span>
              </button>
              {showWriter && (
                <Textarea value={editedSystemPrompt} onChange={e => setEditedSystemPrompt(e.target.value)} rows={5} className="mt-2 resize-none text-xs font-mono" />
              )}
            </div>

            {/* Output Sections */}
            <div>
              <Label className="text-sm font-medium mb-2 block">Output Sections <Badge variant="secondary">{editedSections.length}</Badge></Label>
              <div className="space-y-1 mb-2">
                {editedSections.map((sec, idx) => (
                  <div key={idx} className="flex items-center gap-2 bg-muted/40 rounded px-3 py-1.5">
                    <span className="text-xs text-muted-foreground w-5">{idx + 1}.</span>
                    <Input
                      value={sec}
                      onChange={e => { const c = [...editedSections]; c[idx] = e.target.value; setEditedSections(c); }}
                      className="h-7 text-sm bg-transparent border-0 p-0 focus-visible:ring-0"
                    />
                    <Button variant="ghost" size="icon" className="h-6 w-6 shrink-0" onClick={() => removeSection(idx)}>
                      <X className="w-3 h-3" />
                    </Button>
                  </div>
                ))}
              </div>
              <div className="flex gap-2">
                <Input placeholder="Add section…" value={newSection} onChange={e => setNewSection(e.target.value)}
                  onKeyDown={e => e.key === "Enter" && addSection()} className="h-8 text-sm" />
                <Button size="sm" variant="outline" onClick={addSection} className="gap-1 h-8"><Plus className="w-3 h-3" />Add</Button>
              </div>
            </div>

            {/* RAG Keywords */}
            <div>
              <Label className="text-sm font-medium mb-2 block">Knowledge Search Keywords <span className="text-muted-foreground font-normal text-xs">(focuses what content is retrieved)</span></Label>
              <div className="flex flex-wrap gap-1 mb-2">
                {editedKeywords.map(kw => (
                  <Badge key={kw} variant="secondary" className="gap-1 cursor-pointer" onClick={() => removeKeyword(kw)}>
                    {kw} <X className="w-3 h-3" />
                  </Badge>
                ))}
              </div>
              <div className="flex gap-2">
                <Input placeholder="Add keyword…" value={newKeyword} onChange={e => setNewKeyword(e.target.value)}
                  onKeyDown={e => e.key === "Enter" && addKeyword()} className="h-8 text-sm" />
                <Button size="sm" variant="outline" onClick={addKeyword} className="gap-1 h-8"><Plus className="w-3 h-3" />Add</Button>
              </div>
            </div>

            <div className="flex gap-2 pt-2">
              <Button variant="outline" onClick={() => setStep(1)} className="gap-1"><ArrowLeft className="w-4 h-4" />Back</Button>
              <Button onClick={() => setStep(3)} className="gap-1 ml-auto">Next: Save →</Button>
            </div>
          </div>
        )}

        {/* ── Step 3: Save ── */}
        {step === 3 && (
          <div className="space-y-4">
            <div>
              <Label className="text-sm font-medium mb-1 block">Agent Name</Label>
              <Input value={agentName} onChange={e => setAgentName(e.target.value)} placeholder="e.g. Meeting Transcript Summarizer" />
            </div>
            <div>
              <Label className="text-sm font-medium mb-1 block">Description <span className="text-muted-foreground font-normal">(optional)</span></Label>
              <Textarea value={agentDesc} onChange={e => setAgentDesc(e.target.value)} placeholder="Brief description of what this agent produces…" rows={2} className="resize-none" />
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <Label className="text-sm font-medium mb-1 block">Default model</Label>
                <Select value={modelConfig} onValueChange={setModelConfig} disabled={modelsLoading}>
                  <SelectTrigger><SelectValue placeholder="Select model…" /></SelectTrigger>
                  <SelectContent>
                    {modelsLoading
                      ? <SelectItem value="__loading__" disabled>Loading models…</SelectItem>
                      : models.map(m => <SelectItem key={m.value} value={m.value}>{m.label}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="text-sm font-medium mb-1 block">Temperature</Label>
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
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <Label className="text-sm font-medium mb-1 block">Max tokens</Label>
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
              <div>
                <Label className="text-sm font-medium mb-1 block">Allowed tools</Label>
                <Input
                  value={allowedTools.join(", ")}
                  onChange={e => setAllowedTools(e.target.value.split(",").map(item => item.trim()).filter(Boolean))}
                  placeholder="tool_a, tool_b"
                  className="h-10 text-sm"
                />
                <p className="text-xs text-muted-foreground mt-1">Comma-separated tool names to enable for this agent.</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <Switch id="status" checked={status === "active"} onCheckedChange={checked => setStatus(checked ? "active" : "disabled")} />
              <Label htmlFor="status" className="text-sm cursor-pointer">
                Agent is active
              </Label>
            </div>
            <div className="flex items-center gap-3">
              <Switch id="shared" checked={isShared} onCheckedChange={setIsShared} />
              <Label htmlFor="shared" className="text-sm cursor-pointer">
                Share with team <span className="text-muted-foreground">(visible to all users)</span>
              </Label>
            </div>

            <div className="bg-muted/30 rounded-lg p-4 text-sm space-y-2">
              <p className="font-medium text-muted-foreground mb-2">Pipeline summary</p>
              <div className="flex items-center gap-1.5 flex-wrap">
                {editedSteps.map((s, i) => (
                  <span key={i} className="flex items-center gap-1">
                    <span className="text-xs bg-background border rounded px-2 py-0.5">{s.icon} {s.name}</span>
                    <ArrowRight className="w-3 h-3 text-muted-foreground/50" />
                  </span>
                ))}
                <span className="text-xs bg-violet-500/10 border border-violet-500/20 rounded px-2 py-0.5 text-violet-400">✍️ Writer</span>
              </div>
              <div className="flex gap-4 text-xs text-muted-foreground pt-1">
                <span>{editedSteps.length} analysis agents</span>
                <span>{editedSections.length} output sections</span>
                <span>{editedKeywords.length} search keywords</span>
              </div>
            </div>

            <div className="flex gap-2 pt-2">
              <Button variant="outline" onClick={() => setStep(2)} className="gap-1"><ArrowLeft className="w-4 h-4" />Back</Button>
              <Button onClick={handleSave} disabled={saving || !agentName.trim()} className="gap-1 ml-auto">
                {saving ? <><Loader2 className="w-4 h-4 animate-spin" />Saving…</> : <><Save className="w-4 h-4" />Save Agent</>}
              </Button>
            </div>
          </div>
        )}

        {step !== 2 && step !== 3 && <DialogFooter />}
      </DialogContent>
    </Dialog>
  );
}
