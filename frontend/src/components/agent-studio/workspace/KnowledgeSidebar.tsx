import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Loader2, Upload, FileText, Trash2, Wrench, Database } from "lucide-react";
import { api, agentStudioApi, AgentDocument, AgentTool, CustomAgent, Project } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

const NONE = "__none__";

interface KnowledgeSidebarProps {
  agent: CustomAgent;
  projectId: string | null;
  onProjectChange: (projectId: string | null) => void;
}

/** Right-rail knowledge + tools panel for the active agent. */
export function KnowledgeSidebar({ agent, projectId, onProjectChange }: KnowledgeSidebarProps) {
  const { toast } = useToast();
  const [documents, setDocuments] = useState<AgentDocument[]>([]);
  const [tools, setTools] = useState<AgentTool[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [uploading, setUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const isTemplate = agent.is_template;

  const load = async () => {
    try { setDocuments(await agentStudioApi.listDocuments(agent.id)); } catch { /* noop */ }
  };

  useEffect(() => {
    load();
    agentStudioApi.listTools().then(setTools).catch(() => {});
    api.listProjects().then(list => setProjects(list.filter(p => p.status === "ready"))).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agent.id]);

  const upload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const doc = await agentStudioApi.uploadDocument(agent.id, file);
      toast({ title: "Document indexed", description: `${doc.file_name} → ${doc.chunk_count} chunks` });
      await load();
    } catch (err: any) {
      toast({ title: "Upload failed", description: err.message, variant: "destructive" });
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const remove = async (id: string) => {
    try {
      await agentStudioApi.deleteDocument(agent.id, id);
      setDocuments(prev => prev.filter(d => d.id !== id));
    } catch (err: any) {
      toast({ title: "Delete failed", description: err.message, variant: "destructive" });
    }
  };

  const allowed = new Set(agent.allowed_tools || []);

  return (
    <div className="flex flex-col h-full text-sm">
      {/* Project knowledge base */}
      <div className="p-3 border-b">
        <span className="font-medium flex items-center gap-1.5 mb-2"><Database className="w-4 h-4" /> Project Knowledge Base</span>
        <Select value={projectId ?? NONE} onValueChange={v => onProjectChange(v === NONE ? null : v)}>
          <SelectTrigger className="h-8 text-xs">
            <SelectValue placeholder="Select a project…" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NONE} className="text-xs">None (agent documents only)</SelectItem>
            {projects.map(p => (
              <SelectItem key={p.id} value={p.id} className="text-xs">{p.name}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        {projects.length === 0 ? (
          <p className="text-[11px] text-muted-foreground mt-1.5">No indexed projects available.</p>
        ) : (
          <p className="text-[11px] text-muted-foreground mt-1.5">
            Project content is merged with this agent's uploaded documents.
          </p>
        )}
      </div>

      {/* Knowledge base */}
      <div className="p-3 border-b">
        <div className="flex items-center justify-between mb-2">
          <span className="font-medium flex items-center gap-1.5"><FileText className="w-4 h-4" /> Knowledge Base</span>
          {!isTemplate ? (
            <Button size="sm" variant="outline" className="h-7 gap-1.5" disabled={uploading}
              onClick={() => fileInput.current?.click()}>
              {uploading ? <Loader2 className="w-3 h-3 animate-spin" /> : <Upload className="w-3 h-3" />} Upload
            </Button>
          ) : <span className="text-[10px] text-muted-foreground italic">Duplicate to add</span>}
          <input ref={fileInput} type="file" className="hidden"
            accept=".pdf,.docx,.doc,.txt,.md,.pptx,.rtf,.log" onChange={upload} />
        </div>
        {documents.length === 0 ? (
          <p className="text-xs text-muted-foreground">No documents. Upload PDF/DOCX/TXT/MD to ground this agent.</p>
        ) : (
          <div className="space-y-1.5">
            {documents.map(d => (
              <div key={d.id} className="rounded-md bg-muted/40 px-2 py-1.5">
                <div className="flex items-center justify-between gap-1">
                  <span className="truncate flex items-center gap-1.5 text-xs">
                    <FileText className="w-3 h-3 shrink-0" /> {d.file_name}
                  </span>
                  {!isTemplate && (
                    <button onClick={() => remove(d.id)} className="text-muted-foreground hover:text-destructive">
                      <Trash2 className="w-3 h-3" />
                    </button>
                  )}
                </div>
                <div className="flex items-center gap-1.5 mt-1">
                  <Badge variant="secondary" className="text-[10px]">{d.chunk_count} chunks</Badge>
                  <Badge variant={d.index_status === "indexed" ? "outline" : d.index_status === "failed" ? "destructive" : "secondary"}
                    className="text-[10px]">{d.index_status}</Badge>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Tools */}
      <div className="p-3 overflow-y-auto">
        <span className="font-medium flex items-center gap-1.5 mb-2"><Wrench className="w-4 h-4" /> Tools</span>
        {tools.length === 0 ? (
          <p className="text-xs text-muted-foreground">No tools registered.</p>
        ) : (
          <div className="space-y-1">
            {tools.map(t => {
              const on = allowed.has(t.name);
              return (
                <div key={t.name} className={`rounded-md px-2 py-1.5 text-xs border ${on ? "border-violet-500/40 bg-violet-500/10" : "border-transparent bg-muted/30 opacity-60"}`}>
                  <div className="flex items-center justify-between">
                    <code className="font-mono">{t.name}</code>
                    {on && <Badge variant="outline" className="text-[10px]">enabled</Badge>}
                  </div>
                  {t.description && <p className="text-muted-foreground mt-0.5 line-clamp-2">{t.description}</p>}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
