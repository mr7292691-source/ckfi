import { Bot, Loader2, Search, Wrench, Sparkles, FileText } from "lucide-react";
import { ChatPhase, PHASE_LABEL } from "./useAgentChat";

const ICON: Partial<Record<ChatPhase, JSX.Element>> = {
  thinking: <Loader2 className="w-3.5 h-3.5 animate-spin" />,
  searching_kb: <Search className="w-3.5 h-3.5" />,
  running_tools: <Wrench className="w-3.5 h-3.5" />,
  calling_llm: <Sparkles className="w-3.5 h-3.5" />,
  formatting: <FileText className="w-3.5 h-3.5" />,
};

/** Live "thinking…" row shown while an execution is in flight. */
export function AgentStatus({ phase, agentName }: { phase: ChatPhase; agentName: string }) {
  return (
    <div className="flex gap-3">
      <div className="w-8 h-8 rounded-lg bg-violet-500/15 flex items-center justify-center shrink-0">
        <Bot className="w-4 h-4 text-violet-400" />
      </div>
      <div className="flex-1">
        <div className="text-[11px] text-muted-foreground mb-1">{agentName}</div>
        <div className="inline-flex items-center gap-2 rounded-xl bg-muted/50 px-3.5 py-2.5 text-sm text-muted-foreground">
          {ICON[phase] ?? <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          <span>{PHASE_LABEL[phase]}</span>
        </div>
      </div>
    </div>
  );
}
