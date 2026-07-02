import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Loader2, Plus, Wand2, Shield, Bot, Search, ArrowLeft } from "lucide-react";
import { agentStudioApi, CustomAgent } from "@/lib/api";
import { AgentCard } from "@/components/agent-studio/AgentCard";
import { AgentCreatorModal } from "@/components/agent-studio/AgentCreatorModal";
import { RunAgentModal } from "@/components/agent-studio/RunAgentModal";
import { useToast } from "@/hooks/use-toast";

export default function AgentStudioPage() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [agents, setAgents] = useState<CustomAgent[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [creatorOpen, setCreatorOpen] = useState(false);
  const [editAgent, setEditAgent] = useState<CustomAgent | null>(null);
  const [runAgent, setRunAgent] = useState<CustomAgent | null>(null);

  const fetchAgents = async () => {
    setLoading(true);
    try {
      const list = await agentStudioApi.listAgents(true);
      setAgents(list);
    } catch (err: any) {
      toast({ title: "Failed to load agents", description: err.message, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchAgents(); }, []);

  const templates  = agents.filter(a => a.is_template);
  const myAgents   = agents.filter(a => !a.is_template);
  const filtered   = (list: CustomAgent[]) =>
    search ? list.filter(a => a.name.toLowerCase().includes(search.toLowerCase()) || (a.description || "").toLowerCase().includes(search.toLowerCase()) || a.objective.toLowerCase().includes(search.toLowerCase())) : list;

  const handleSaved = (agent: CustomAgent) => {
    setAgents(prev => {
      const exists = prev.find(a => a.id === agent.id);
      return exists ? prev.map(a => a.id === agent.id ? agent : a) : [agent, ...prev];
    });
  };
  const handleDuplicated = (agent: CustomAgent) => setAgents(prev => [agent, ...prev]);
  const handleDeleted = (id: string) => setAgents(prev => prev.filter(a => a.id !== id));

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <div className="border-b bg-card/50">
        <div className="max-w-6xl mx-auto px-6 py-6">
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <Button variant="ghost" size="icon" className="h-9 w-9 shrink-0" onClick={() => navigate("/")} title="Back to home">
                <ArrowLeft className="w-4 h-4" />
              </Button>
              <div className="w-10 h-10 rounded-xl bg-violet-500/10 flex items-center justify-center">
                <Wand2 className="w-5 h-5 text-violet-400" />
              </div>
              <div>
                <h1 className="text-xl font-semibold">Agent Studio</h1>
                <p className="text-sm text-muted-foreground">Build custom AI agents for your knowledge fabric</p>
              </div>
            </div>
            <Button onClick={() => { setEditAgent(null); setCreatorOpen(true); }} className="gap-2">
              <Plus className="w-4 h-4" />New Agent
            </Button>
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-6 py-8 space-y-8">
        {/* Search */}
        <div className="relative max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
          <Input
            placeholder="Search agents…"
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-20">
            <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
          </div>
        ) : (
          <Tabs defaultValue="my-agents">
            <TabsList>
              <TabsTrigger value="my-agents" className="gap-2">
                <Bot className="w-4 h-4" />My Agents
                {myAgents.length > 0 && <Badge variant="secondary" className="ml-1">{myAgents.length}</Badge>}
              </TabsTrigger>
              <TabsTrigger value="templates" className="gap-2">
                <Shield className="w-4 h-4" />Built-in Templates
                <Badge variant="secondary" className="ml-1">{templates.length}</Badge>
              </TabsTrigger>
            </TabsList>

            {/* My Agents */}
            <TabsContent value="my-agents" className="mt-6">
              {filtered(myAgents).length === 0 ? (
                <div className="text-center py-16 space-y-4">
                  <div className="w-16 h-16 rounded-2xl bg-violet-500/10 flex items-center justify-center mx-auto">
                    <Bot className="w-8 h-8 text-violet-400" />
                  </div>
                  <div>
                    <p className="font-medium">No custom agents yet</p>
                    <p className="text-sm text-muted-foreground mt-1">
                      {search ? "No agents match your search." : "Create your first agent or duplicate a built-in template."}
                    </p>
                  </div>
                  {!search && (
                    <Button onClick={() => { setEditAgent(null); setCreatorOpen(true); }} className="gap-2">
                      <Plus className="w-4 h-4" />Create Agent
                    </Button>
                  )}
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {filtered(myAgents).map(agent => (
                    <AgentCard
                      key={agent.id}
                      agent={agent}
                      onRun={a => setRunAgent(a)}
                      onChat={a => navigate(`/agent-studio/${a.id}`)}
                      onEdit={a => { setEditAgent(a); setCreatorOpen(true); }}
                      onDuplicated={handleDuplicated}
                      onDeleted={handleDeleted}
                    />
                  ))}
                </div>
              )}
            </TabsContent>

            {/* Templates */}
            <TabsContent value="templates" className="mt-6">
              <p className="text-sm text-muted-foreground mb-4">
                Ready-to-use agents built for common enterprise use cases. Duplicate any template to customise it.
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {filtered(templates).map(agent => (
                  <AgentCard
                    key={agent.id}
                    agent={agent}
                    onRun={a => setRunAgent(a)}
                    onChat={a => navigate(`/agent-studio/${a.id}`)}
                    onEdit={a => { setEditAgent(a); setCreatorOpen(true); }}
                    onDuplicated={handleDuplicated}
                    onDeleted={handleDeleted}
                  />
                ))}
              </div>
            </TabsContent>
          </Tabs>
        )}
      </div>

      {/* Modals */}
      <AgentCreatorModal
        open={creatorOpen}
        onClose={() => { setCreatorOpen(false); setEditAgent(null); }}
        onSaved={handleSaved}
        prefill={editAgent}
      />
      <RunAgentModal
        agent={runAgent}
        open={!!runAgent}
        onClose={() => setRunAgent(null)}
      />
    </div>
  );
}
