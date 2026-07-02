import { useState, useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Loader2, Send, Bot, Upload, FileText, Trash2, Wrench, Sparkles, Clock,
} from "lucide-react";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  agentStudioApi, getAvailableModels, ModelOption, CustomAgent, AgentDocument, AgentExecuteResponse,
} from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

interface AgentChatModalProps {
  agent: CustomAgent | null;
  open: boolean;
  onClose: () => void;
}

/**
 * Standalone agent execution: query → agent KB → tools → LLM → response.
 * This is the lightweight, synchronous path (mode="standalone"), distinct from
 * the heavy project pipeline run handled by RunAgentModal.
 */
export function AgentChatModal({ agent, open, onClose }: AgentChatModalProps) {
  const { toast } = useToast();
  const [query, setQuery] = useState("");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<AgentExecuteResponse | null>(null);
  const [documents, setDocuments] = useState<AgentDocument[]>([]);
  const [uploading, setUploading] = useState(false);
  const [models, setModels] = useState<ModelOption[]>([]);
  const [selectedModel, setSelectedModel] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open && agent) {
      setQuery("");
      setResult(null);
      loadDocuments();
      getAvailableModels().then(list => {
        setModels(list);
        const agentModel = list.find(m => m.value === agent.model);
        setSelectedModel(agentModel ? agent.model : (list[0]?.value ?? agent.model));
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, agent?.id]);

  const loadDocuments = async () => {
    if (!agent) return;
    try {
      setDocuments(await agentStudioApi.listDocuments(agent.id));
    } catch {
      /* non-fatal */
    }
  };

  const handleRun = async () => {
    if (!agent || !query.trim()) return;
    setRunning(true);
    setResult(null);
    try {
      const res = await agentStudioApi.executeAgent(agent.id, {
        query: query.trim(),
        mode: "standalone",
        model: selectedModel || undefined,
      });
      setResult(res);
      if (res.status === "failed") {
        toast({ title: "Execution failed", description: res.error_message || "Unknown error", variant: "destructive" });
      }
    } catch (err: any) {
      toast({ title: "Execution failed", description: err.message, variant: "destructive" });
    } finally {
      setRunning(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !agent) return;
    setUploading(true);
    try {
      const doc = await agentStudioApi.uploadDocument(agent.id, file);
      toast({ title: "Document indexed", description: `${doc.file_name} → ${doc.chunk_count} chunks` });
      await loadDocuments();
    } catch (err: any) {
      toast({ title: "Upload failed", description: err.message, variant: "destructive" });
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const handleDeleteDoc = async (docId: string) => {
    if (!agent) return;
    try {
      await agentStudioApi.deleteDocument(agent.id, docId);
      setDocuments(prev => prev.filter(d => d.id !== docId));
    } catch (err: any) {
      toast({ title: "Delete failed", description: err.message, variant: "destructive" });
    }
  };

  if (!agent) return null;

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] flex flex-col">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Bot className="w-5 h-5 text-violet-400" />
            {agent.name}
            <Badge variant="outline" className="ml-1">standalone</Badge>
          </DialogTitle>
        </DialogHeader>

        <ScrollArea className="flex-1 pr-3">
          <div className="space-y-4">
            {/* Knowledge base */}
            <div className="rounded-lg border p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium flex items-center gap-1.5">
                  <FileText className="w-4 h-4" /> Knowledge Base
                </span>
                {agent.is_template ? (
                  <span className="text-xs text-muted-foreground italic">Duplicate to add docs</span>
                ) : (
                  <>
                    <Button size="sm" variant="outline" className="h-7 gap-1.5"
                      disabled={uploading} onClick={() => fileInput.current?.click()}>
                      {uploading ? <Loader2 className="w-3 h-3 animate-spin" /> : <Upload className="w-3 h-3" />}
                      Upload
                    </Button>
                    <input ref={fileInput} type="file" className="hidden"
                      accept=".pdf,.docx,.doc,.txt,.md,.pptx,.rtf,.log" onChange={handleUpload} />
                  </>
                )}
              </div>
              {documents.length === 0 ? (
                <p className="text-xs text-muted-foreground">No documents. Upload PDF/DOCX/TXT/MD to ground this agent.</p>
              ) : (
                <div className="space-y-1">
                  {documents.map(d => (
                    <div key={d.id} className="flex items-center justify-between text-xs bg-muted/40 rounded px-2 py-1">
                      <span className="truncate flex items-center gap-1.5">
                        <FileText className="w-3 h-3 shrink-0" />
                        {d.file_name}
                        <Badge variant="secondary" className="text-[10px]">{d.chunk_count} chunks</Badge>
                        {d.index_status === "failed" && <Badge variant="destructive" className="text-[10px]">failed</Badge>}
                      </span>
                      {!agent.is_template && (
                        <Button size="icon" variant="ghost" className="h-6 w-6" onClick={() => handleDeleteDoc(d.id)}>
                          <Trash2 className="w-3 h-3" />
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Query */}
            <div className="space-y-2">
              <Textarea
                placeholder="Ask this agent a question or give it a task…"
                value={query}
                onChange={e => setQuery(e.target.value)}
                rows={3}
                onKeyDown={e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) handleRun(); }}
              />
              <div className="flex items-center justify-between gap-2">
                <Select value={selectedModel} onValueChange={setSelectedModel} disabled={models.length === 0}>
                  <SelectTrigger className="h-8 text-xs w-52">
                    <SelectValue placeholder="Select model…" />
                  </SelectTrigger>
                  <SelectContent>
                    {models.map(m => <SelectItem key={m.value} value={m.value}>{m.label}</SelectItem>)}
                  </SelectContent>
                </Select>
                <span className="text-xs text-muted-foreground hidden sm:block">⌘/Ctrl+Enter to run</span>
                <Button onClick={handleRun} disabled={running || !query.trim()} className="gap-1.5">
                  {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                  Run Agent
                </Button>
              </div>
            </div>

            {/* Result */}
            {result && result.status !== "failed" && (
              <div className="rounded-lg border p-3 space-y-3">
                <div className="flex items-center gap-2 text-xs text-muted-foreground flex-wrap">
                  <Sparkles className="w-3.5 h-3.5 text-violet-400" />
                  {result.model && <Badge variant="outline">{result.model}</Badge>}
                  {result.latency_ms != null && (
                    <span className="flex items-center gap-1"><Clock className="w-3 h-3" />{(result.latency_ms / 1000).toFixed(1)}s</span>
                  )}
                  {result.token_count != null && <span>{result.token_count} tokens</span>}
                  {result.cost != null && <span>${result.cost.toFixed(4)}</span>}
                </div>

                <div className="text-sm whitespace-pre-wrap leading-relaxed">{result.response}</div>

                {result.tools_used.length > 0 && (
                  <div className="space-y-1 border-t pt-2">
                    <span className="text-xs font-medium flex items-center gap-1.5"><Wrench className="w-3.5 h-3.5" /> Tools used</span>
                    <div className="flex flex-wrap gap-1.5">
                      {result.tools_used.map((t, i) => (
                        <Badge key={i} variant={t.ok ? "secondary" : "destructive"} className="text-[10px]">{t.name}</Badge>
                      ))}
                    </div>
                  </div>
                )}

                {result.sources.length > 0 && (
                  <div className="space-y-1 border-t pt-2">
                    <span className="text-xs font-medium">Sources</span>
                    <div className="flex flex-wrap gap-1.5">
                      {result.sources.map((s, i) => (
                        <Badge key={i} variant="outline" className="text-[10px]">{s.source}</Badge>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </ScrollArea>
      </DialogContent>
    </Dialog>
  );
}
