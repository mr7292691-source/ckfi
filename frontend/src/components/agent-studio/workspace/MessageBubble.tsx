import { memo, useState, lazy, Suspense } from "react";
import { Badge } from "@/components/ui/badge";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Bot, User, Copy, Check, RotateCcw, ChevronDown, ChevronRight,
  Wrench, FileText, Coins, Clock, Cpu, AlertTriangle, ShieldAlert,
  Download, Loader2, FileType, FileCode,
} from "lucide-react";
import { ChatMessage } from "@/lib/agentConversations";
import { agentStudioApi, downloadFile } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

// Lazy-load the markdown renderer (pulls in highlight.js + remark/rehype on demand)
const MarkdownRenderer = lazy(() =>
  import("./MarkdownRenderer").then(m => ({ default: m.MarkdownRenderer }))
);

interface Props {
  message: ChatMessage;
  agentName: string;
  isStreaming: boolean;
  canRegenerate: boolean;
  onRegenerate: () => void;
}

export const MessageBubble = memo(function MessageBubble({
  message, agentName, isStreaming, canRegenerate, onRegenerate,
}: Props) {
  const { toast } = useToast();
  const [copied, setCopied] = useState(false);
  const [showSources, setShowSources] = useState(false);
  const [showTools, setShowTools] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const isUser = message.role === "user";
  const failed = message.status === "failed";
  const blocked = message.status === "blocked";

  const copy = () => {
    navigator.clipboard.writeText(message.content).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };

  const FORMATS = [
    { fmt: "pdf" as const, label: "PDF", ext: "pdf", icon: FileText },
    { fmt: "word" as const, label: "Word", ext: "docx", icon: FileType },
    { fmt: "txt" as const, label: "Text", ext: "txt", icon: FileText },
    { fmt: "md" as const, label: "Markdown", ext: "md", icon: FileCode },
  ];

  const download = async (fmt: "pdf" | "word" | "txt" | "md", ext: string) => {
    setDownloading(true);
    try {
      const blob = await agentStudioApi.exportContent(message.content, agentName, fmt);
      const stamp = new Date().toISOString().slice(0, 10);
      const safe = agentName.replace(/[^a-z0-9_-]+/gi, "_");
      downloadFile(blob, `${safe}_${stamp}.${ext}`);
    } catch (err: any) {
      toast({ title: "Download failed", description: err.message, variant: "destructive" });
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className={`flex gap-3 ${isUser ? "flex-row-reverse" : ""}`}>
      <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5
        ${isUser ? "bg-blue-500/15" : "bg-violet-500/15"}`}>
        {isUser ? <User className="w-4 h-4 text-blue-400" /> : <Bot className="w-4 h-4 text-violet-400" />}
      </div>

      <div className={`flex-1 min-w-0 ${isUser ? "flex flex-col items-end" : ""}`}>
        <div className="text-[11px] text-muted-foreground mb-1">{isUser ? "You" : agentName}</div>

        <div className={`rounded-xl px-3.5 py-2.5 max-w-full
          ${isUser ? "bg-blue-500/10"
            : failed ? "bg-destructive/10 border border-destructive/30"
            : blocked ? "bg-amber-500/10 border border-amber-500/30"
            : "bg-muted/50"}`}>
          {failed ? (
            <div className="flex items-start gap-2 text-sm text-destructive">
              <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
              <span>{message.content}</span>
            </div>
          ) : blocked ? (
            <div className="flex items-start gap-2 text-sm text-amber-500">
              <ShieldAlert className="w-4 h-4 mt-0.5 shrink-0" />
              <span>{message.content}</span>
            </div>
          ) : isUser ? (
            <p className="text-sm whitespace-pre-wrap leading-relaxed">{message.content}</p>
          ) : (
            <>
              <Suspense fallback={<p className="text-sm whitespace-pre-wrap leading-relaxed">{message.content}</p>}>
                <MarkdownRenderer content={message.content} />
              </Suspense>
              {isStreaming && <span className="inline-block w-1.5 h-4 align-middle bg-violet-400 animate-pulse ml-0.5" />}
            </>
          )}
        </div>

        {/* Assistant footer: metadata, toolbar, sources, tools */}
        {!isUser && !failed && message.status === "complete" && (
          <div className="mt-1.5 w-full space-y-1.5">
            {/* metadata chips */}
            <div className="flex items-center gap-3 text-[11px] text-muted-foreground flex-wrap">
              {message.model && <span className="flex items-center gap-1"><Cpu className="w-3 h-3" />{message.model}</span>}
              {message.latency_ms != null && <span className="flex items-center gap-1"><Clock className="w-3 h-3" />{(message.latency_ms / 1000).toFixed(1)}s</span>}
              {message.token_count != null && <span>{message.token_count} tok</span>}
              {message.cost != null && <span className="flex items-center gap-1"><Coins className="w-3 h-3" />${message.cost.toFixed(4)}</span>}
            </div>

            {/* toolbar */}
            <div className="flex items-center gap-2 text-muted-foreground">
              <button onClick={copy} className="hover:text-foreground" title="Copy">
                {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              </button>
              {canRegenerate && (
                <button onClick={onRegenerate} className="hover:text-foreground" title="Regenerate">
                  <RotateCcw className="w-3.5 h-3.5" />
                </button>
              )}
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <button className="hover:text-foreground" title="Download" disabled={downloading}>
                    {downloading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                  </button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start">
                  {FORMATS.map(({ fmt, label, ext, icon: Icon }) => (
                    <DropdownMenuItem key={fmt} onClick={() => download(fmt, ext)} className="gap-2 text-xs">
                      <Icon className="w-3.5 h-3.5" /> Download as {label}
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
              {!!message.tools_used?.length && (
                <button onClick={() => setShowTools(s => !s)} className="hover:text-foreground flex items-center gap-1 text-[11px]" title="Tools used">
                  <Wrench className="w-3.5 h-3.5" /> {message.tools_used.length}
                  {showTools ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
                </button>
              )}
              {!!message.sources?.length && (
                <button onClick={() => setShowSources(s => !s)} className="hover:text-foreground flex items-center gap-1 text-[11px]" title="Sources">
                  <FileText className="w-3.5 h-3.5" /> {message.sources.length}
                  {showSources ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
                </button>
              )}
            </div>

            {/* tool timeline */}
            {showTools && !!message.tools_used?.length && (
              <div className="rounded-md border bg-muted/30 p-2 space-y-1">
                {message.tools_used.map((t: any, i: number) => (
                  <div key={i} className="flex items-center justify-between text-[11px]">
                    <code className="font-mono">{t.name}</code>
                    <Badge variant={t.ok ? "secondary" : "destructive"} className="text-[10px]">{t.ok ? "ok" : "failed"}</Badge>
                  </div>
                ))}
              </div>
            )}

            {/* sources */}
            {showSources && !!message.sources?.length && (
              <div className="rounded-md border bg-muted/30 p-2 space-y-1">
                {message.sources.map((s: any, i: number) => (
                  <div key={i} className="flex items-center justify-between text-[11px]">
                    <span className="truncate flex items-center gap-1.5">
                      <FileText className="w-3 h-3 shrink-0" />{s.source}
                      <Badge variant="outline" className="text-[10px]">{s.type}</Badge>
                    </span>
                    {s.score != null && <span className="text-muted-foreground">{Number(s.score).toFixed(2)}</span>}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
});
