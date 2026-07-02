import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Popover, PopoverContent, PopoverTrigger,
} from "@/components/ui/popover";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  ArrowLeft, Bot, Settings2, PanelRightClose, PanelRight, Sparkles,
} from "lucide-react";
import { CustomAgent, getAvailableModels, ModelOption } from "@/lib/api";
import { Conversation, conversationStore } from "@/lib/agentConversations";
import { getLinkedProject, setLinkedProject } from "@/lib/agentSettings";
import { Database } from "lucide-react";
import { ConversationList } from "./ConversationList";
import { KnowledgeSidebar } from "./KnowledgeSidebar";
import { MessageBubble } from "./MessageBubble";
import { ChatInput } from "./ChatInput";
import { AgentStatus } from "./AgentStatus";
import { useAgentChat } from "./useAgentChat";

/**
 * Full Copilot-style AI workspace for a single agent:
 *   [conversations] | [chat] | [knowledge + tools inspector]
 */
export function AgentWorkspace({ agent: initialAgent }: { agent: CustomAgent }) {
  const navigate = useNavigate();
  const [agent, setAgent] = useState(initialAgent);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [showInspector, setShowInspector] = useState(true);
  const [models, setModels] = useState<ModelOption[]>([]);
  const [projectId, setProjectId] = useState<string | null>(() => getLinkedProject(initialAgent.id));
  const scrollRef = useRef<HTMLDivElement>(null);

  const handleProjectChange = useCallback((id: string | null) => {
    setProjectId(id);
    setLinkedProject(agent.id, id);
  }, [agent.id]);

  const refresh = useCallback(() => setConversations(conversationStore.list(agent.id)), [agent.id]);

  // Initial load: hydrate conversations, open or create the first one
  useEffect(() => {
    const list = conversationStore.list(agent.id);
    if (list.length === 0) {
      const c = conversationStore.create(agent.id);
      setConversations([c]);
      setActiveId(c.id);
    } else {
      setConversations(list);
      setActiveId(list[0].id);
    }
    getAvailableModels().then(setModels).catch(() => {});
  }, [agent.id]);

  const active = useMemo(() => conversations.find(c => c.id === activeId) ?? null, [conversations, activeId]);

  const handleChange = useCallback((conv: Conversation) => {
    setConversations(conversationStore.list(conv.agentId));
  }, []);

  const { messages, phase, running, streamingId, send, regenerate, stop } = useAgentChat({
    agent, conversation: active, onChange: handleChange, projectId,
  });

  // Auto-scroll to the newest message
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, phase]);

  const newChat = () => {
    const c = conversationStore.create(agent.id);
    refresh();
    setActiveId(c.id);
  };

  const lastAssistantId = [...messages].reverse().find(m => m.role === "assistant")?.id;

  const updateModel = (value: string) => setAgent(a => ({ ...a, model: value }));

  return (
    <div className="h-screen flex flex-col bg-background">
      {/* Header */}
      <header className="border-b bg-card/50 px-4 py-2.5 flex items-center gap-3">
        <Button variant="ghost" size="icon" className="h-8 w-8" onClick={() => navigate("/agent-studio")} title="Back to Agent Studio">
          <ArrowLeft className="w-4 h-4" />
        </Button>
        <div className="w-9 h-9 rounded-lg bg-violet-500/15 flex items-center justify-center">
          <Bot className="w-4 h-4 text-violet-400" />
        </div>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="font-semibold truncate">{agent.name}</h1>
            {agent.is_template && <Badge variant="secondary" className="text-[10px]">Built-in</Badge>}
            {agent.status === "disabled" && <Badge variant="destructive" className="text-[10px]">disabled</Badge>}
          </div>
          {agent.description && <p className="text-xs text-muted-foreground truncate">{agent.description}</p>}
        </div>
        <div className="ml-auto flex items-center gap-2">
          <Badge variant="outline" className="gap-1 text-[11px]"><Sparkles className="w-3 h-3" />{agent.model}</Badge>
          {projectId && (
            <Badge variant="secondary" className="gap-1 text-[11px]" title="Grounded on a project knowledge base">
              <Database className="w-3 h-3" />Project KB
            </Badge>
          )}

          {/* Inline settings */}
          <Popover>
            <PopoverTrigger asChild>
              <Button variant="ghost" size="icon" className="h-8 w-8" title="Agent settings"><Settings2 className="w-4 h-4" /></Button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-72 space-y-4">
              <div className="space-y-1.5">
                <Label className="text-xs">Model</Label>
                <Select value={agent.model} onValueChange={updateModel} disabled={models.length === 0}>
                  <SelectTrigger className="h-8 text-xs"><SelectValue placeholder="Model" /></SelectTrigger>
                  <SelectContent>
                    {models.map(m => <SelectItem key={m.value} value={m.value} className="text-xs">{m.label}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs flex justify-between"><span>Temperature</span><span>{agent.temperature.toFixed(1)}</span></Label>
                <Slider value={[agent.temperature]} min={0} max={2} step={0.1}
                  onValueChange={([v]) => setAgent(a => ({ ...a, temperature: v }))} />
              </div>
              <p className="text-[10px] text-muted-foreground">
                Changes apply to this session. Save them permanently from the agent editor.
              </p>
            </PopoverContent>
          </Popover>

          <Button variant="ghost" size="icon" className="h-8 w-8" onClick={() => setShowInspector(s => !s)}
            title={showInspector ? "Hide knowledge panel" : "Show knowledge panel"}>
            {showInspector ? <PanelRightClose className="w-4 h-4" /> : <PanelRight className="w-4 h-4" />}
          </Button>
        </div>
      </header>

      {/* Body: 3-pane */}
      <div className="flex-1 flex min-h-0">
        {/* Left: conversations */}
        <aside className="w-64 border-r shrink-0 hidden md:flex flex-col">
          <ConversationList
            conversations={conversations}
            activeId={activeId}
            onSelect={setActiveId}
            onNew={newChat}
            onRename={(id, title) => { conversationStore.rename(agent.id, id, title); refresh(); }}
            onTogglePin={(id) => { conversationStore.togglePin(agent.id, id); refresh(); }}
            onDuplicate={(id) => { const c = conversationStore.duplicate(agent.id, id); refresh(); if (c) setActiveId(c.id); }}
            onDelete={(id) => {
              conversationStore.remove(agent.id, id);
              const list = conversationStore.list(agent.id);
              setConversations(list);
              if (activeId === id) setActiveId(list[0]?.id ?? null);
            }}
          />
        </aside>

        {/* Center: chat */}
        <main className="flex-1 flex flex-col min-w-0">
          <div ref={scrollRef} className="flex-1 overflow-y-auto">
            <div className="max-w-3xl mx-auto px-4 py-6 space-y-6">
              {messages.length === 0 && phase === "idle" && (
                <div className="text-center py-20 space-y-3">
                  <div className="w-14 h-14 rounded-2xl bg-violet-500/10 flex items-center justify-center mx-auto">
                    <Bot className="w-7 h-7 text-violet-400" />
                  </div>
                  <div>
                    <p className="font-medium">{agent.name}</p>
                    <p className="text-sm text-muted-foreground mt-1 max-w-md mx-auto">
                      {agent.description || agent.objective || "Ask a question to get started."}
                    </p>
                  </div>
                </div>
              )}

              {messages.map(m => (
                <MessageBubble
                  key={m.id}
                  message={m}
                  agentName={agent.name}
                  isStreaming={streamingId === m.id}
                  canRegenerate={!running && m.id === lastAssistantId}
                  onRegenerate={regenerate}
                />
              ))}

              {running && streamingId === null && <AgentStatus phase={phase} agentName={agent.name} />}
            </div>
          </div>

          <ChatInput
            agent={agent}
            running={running}
            onSend={send}
            onStop={stop}
            onUploaded={() => { /* docs panel reloads on its own */ }}
          />
        </main>

        {/* Right: knowledge + tools */}
        {showInspector && (
          <aside className="w-72 border-l shrink-0 hidden lg:flex flex-col overflow-hidden">
            <KnowledgeSidebar agent={agent} projectId={projectId} onProjectChange={handleProjectChange} />
          </aside>
        )}
      </div>
    </div>
  );
}
