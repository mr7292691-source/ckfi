import { useState, useEffect, useRef, useCallback } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ArrowLeft, Settings, Loader2 } from "lucide-react";
import { OverviewTab } from "./detail/OverviewTab";
import { DeliverablesTab } from "./detail/DeliverablesTab";
import { ChatTab } from "./detail/ChatTab";
import { InsightsTab } from "./detail/InsightsTab";
import { AgentRunsTab } from "./detail/AgentRunsTab";
import { api, Project } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";

export const ProjectDetail = () => {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [activeTab, setActiveTab] = useState(searchParams.get("tab") || "overview");
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [runningGenerations, setRunningGenerations] = useState(0);
  const { toast } = useToast();
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const handleRunningCountChange = useCallback((count: number) => {
    setRunningGenerations(count);
  }, []);

  useEffect(() => {
    if (projectId) {
      loadProject();
    }
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [projectId]);

  // Auto-poll while project is processing
  useEffect(() => {
    if (!project) return;
    if (project.status === "pending" || project.status === "processing") {
      if (!pollRef.current) {
        pollRef.current = setInterval(async () => {
          try {
            const updated = await api.getProject(project.id);
            setProject(updated);
            if (updated.status !== "pending" && updated.status !== "processing") {
              clearInterval(pollRef.current!);
              pollRef.current = null;
            }
          } catch { /* ignore */ }
        }, 4000);
      }
    } else {
      if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
    }
  }, [project?.status]);

  const loadProject = async () => {
    if (!projectId) return;
    try {
      const data = await api.getProject(projectId);
      setProject(data);
    } catch (error) {
      console.error('Error loading project:', error);
      toast({
        title: "Error",
        description: "Failed to load project details",
        variant: "destructive",
      });
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-primary" />
      </div>
    );
  }

  if (!project) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <p className="text-muted-foreground mb-4">Project not found</p>
          <Button onClick={() => navigate("/")}>Return to Dashboard</Button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="border-b bg-card shadow-soft sticky top-0 z-10">
        <div className="container mx-auto px-6 py-4">
          <div className="flex items-center justify-between mb-4">
            <Button
              variant="ghost"
              onClick={() => navigate("/")}
              size="sm"
            >
              <ArrowLeft className="w-4 h-4 mr-2" />
              Dashboard
            </Button>
            <div className="flex items-center gap-3">
              {/* ── Patent badge ── */}
              <div className="inline-flex flex-col items-center justify-center bg-amber-400 rounded px-3 py-0.5 border border-amber-500 shadow-sm">
                <span className="text-[9px] font-black tracking-widest uppercase text-stone-900 leading-tight">PATENT FILED</span>
                <span className="text-[9px] font-bold tracking-widest text-stone-900 leading-tight">154270-005</span>
              </div>
              <Button variant="outline" size="sm">
                <Settings className="w-4 h-4 mr-2" />
                Settings
              </Button>
            </div>
          </div>
          <div>
            <h1 className="text-2xl font-bold mb-1">{project.name}</h1>
            <p className="text-sm text-muted-foreground">{project.description}</p>
          </div>
        </div>
      </header>

      <div className="container mx-auto px-6 py-6">
        <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
          <TabsList className="grid w-full grid-cols-5 mb-6">
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="deliverables" className="relative">
              Deliverables
              {runningGenerations > 0 && (
                <span className="absolute -top-1 -right-1 flex h-4 w-4 items-center justify-center rounded-full bg-cyan-500 text-[9px] font-bold text-white">
                  {runningGenerations}
                </span>
              )}
            </TabsTrigger>
            <TabsTrigger value="chat">Chat Assistant</TabsTrigger>
            <TabsTrigger value="insights">Insights</TabsTrigger>
            <TabsTrigger value="agent-runs">Agent Runs</TabsTrigger>
          </TabsList>

          {/*
            forceMount keeps every tab's component alive in the DOM even when
            not active — polling intervals and SSE connections survive tab switches.
            The hidden class hides the inactive content visually.
          */}
          <TabsContent value="overview" forceMount className={cn(activeTab !== "overview" && "hidden")}>
            <OverviewTab project={project} onProjectUpdate={loadProject} />
          </TabsContent>

          <TabsContent value="deliverables" forceMount className={cn(activeTab !== "deliverables" && "hidden")}>
            <DeliverablesTab projectId={project.id!} onRunningCountChange={handleRunningCountChange} />
          </TabsContent>

          <TabsContent value="chat" forceMount className={cn(activeTab !== "chat" && "hidden")}>
            <ChatTab projectId={project.id!} />
          </TabsContent>

          <TabsContent value="insights" forceMount className={cn(activeTab !== "insights" && "hidden")}>
            <InsightsTab projectId={project.id!} />
          </TabsContent>

          <TabsContent value="agent-runs" forceMount className={cn(activeTab !== "agent-runs" && "hidden")}>
            <AgentRunsTab projectId={project.id!} />
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
};
