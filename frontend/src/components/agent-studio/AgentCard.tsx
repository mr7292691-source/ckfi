import { useState } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Play, MoreVertical, Pencil, Copy, Trash2, Shield, Bot, ArrowRight, MessageSquare } from "lucide-react";
import { CustomAgent, agentStudioApi } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

interface AgentCardProps {
  agent: CustomAgent;
  onRun: (agent: CustomAgent) => void;
  onChat?: (agent: CustomAgent) => void;
  onEdit: (agent: CustomAgent) => void;
  onDuplicated: (agent: CustomAgent) => void;
  onDeleted: (agentId: string) => void;
}

export function AgentCard({ agent, onRun, onChat, onEdit, onDuplicated, onDeleted }: AgentCardProps) {
  const { toast } = useToast();
  const [loading, setLoading] = useState(false);

  const steps = agent.pipeline_steps ?? [];
  const isDynamic = steps.length > 0;

  const handleDuplicate = async () => {
    setLoading(true);
    try {
      const copy = await agentStudioApi.duplicateAgent(agent.id);
      toast({ title: "Agent duplicated", description: `"${copy.name}" added to your library.` });
      onDuplicated(copy);
    } catch (err: any) {
      toast({ title: "Duplicate failed", description: err.message, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async () => {
    if (!confirm(`Delete "${agent.name}"? This cannot be undone.`)) return;
    setLoading(true);
    try {
      await agentStudioApi.deleteAgent(agent.id);
      toast({ title: "Agent deleted" });
      onDeleted(agent.id);
    } catch (err: any) {
      toast({ title: "Delete failed", description: err.message, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card className="p-4 hover:border-violet-500/40 transition-colors group">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-start gap-3 flex-1 min-w-0">
          <div className="w-9 h-9 rounded-lg bg-violet-500/10 flex items-center justify-center shrink-0 mt-0.5">
            {agent.is_template ? <Shield className="w-4 h-4 text-violet-400" /> : <Bot className="w-4 h-4 text-violet-400" />}
          </div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-medium text-sm truncate">{agent.name}</span>
              {agent.is_template && <Badge variant="secondary" className="text-xs shrink-0">Built-in</Badge>}
              {agent.is_shared && !agent.is_template && <Badge variant="outline" className="text-xs shrink-0">Shared</Badge>}
            </div>
            {agent.description && (
              <p className="text-xs text-muted-foreground mt-0.5 line-clamp-2">{agent.description}</p>
            )}

            {/* Pipeline flow visualization */}
            {isDynamic ? (
              <div className="flex items-center gap-1 mt-2 flex-wrap">
                {steps.map((s, i) => (
                  <span key={i} className="flex items-center gap-1">
                    <span className="inline-flex items-center gap-1 text-xs bg-muted/60 rounded px-1.5 py-0.5 text-muted-foreground">
                      <span>{s.icon}</span>
                      <span className="max-w-[80px] truncate">{s.name}</span>
                    </span>
                    {i < steps.length - 1 && <ArrowRight className="w-3 h-3 text-muted-foreground/50 shrink-0" />}
                  </span>
                ))}
                <ArrowRight className="w-3 h-3 text-muted-foreground/50 shrink-0" />
                <span className="inline-flex items-center gap-1 text-xs bg-violet-500/10 rounded px-1.5 py-0.5 text-violet-400">
                  ✍️ Writer
                </span>
              </div>
            ) : (
              <div className="flex items-center gap-3 mt-2 text-xs text-muted-foreground">
                <span>{agent.sections.length} sections</span>
                <span>·</span>
                <span>{agent.pipeline_shape || "dynamic"}</span>
              </div>
            )}

            <div className="flex items-center gap-2 mt-1.5 text-xs text-muted-foreground">
              {isDynamic && <span>{agent.sections.length} output sections</span>}
              {isDynamic && <span>·</span>}
              <span>{agent.rag_keywords.length} keywords</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          {onChat && agent.status !== "disabled" && (
            <Button size="sm" variant="outline" className="gap-1.5 h-8" onClick={() => onChat(agent)}>
              <MessageSquare className="w-3 h-3" />
              Chat
            </Button>
          )}
          <Button size="sm" className="gap-1.5 h-8" onClick={() => onRun(agent)} disabled={agent.status === "disabled"}>
            <Play className="w-3 h-3" />
            Run
          </Button>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" className="h-8 w-8" disabled={loading}>
                <MoreVertical className="w-4 h-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {!agent.is_template && (
                <DropdownMenuItem onClick={() => onEdit(agent)}>
                  <Pencil className="w-4 h-4 mr-2" />Edit
                </DropdownMenuItem>
              )}
              <DropdownMenuItem onClick={handleDuplicate}>
                <Copy className="w-4 h-4 mr-2" />Duplicate
              </DropdownMenuItem>
              {!agent.is_template && (
                <>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem onClick={handleDelete} className="text-destructive focus:text-destructive">
                    <Trash2 className="w-4 h-4 mr-2" />Delete
                  </DropdownMenuItem>
                </>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </Card>
  );
}
