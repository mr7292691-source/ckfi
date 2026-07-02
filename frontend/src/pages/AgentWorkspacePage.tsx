import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Loader2, AlertTriangle, ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { agentStudioApi, CustomAgent } from "@/lib/api";
import { AgentWorkspace } from "@/components/agent-studio/workspace/AgentWorkspace";

export default function AgentWorkspacePage() {
  const { agentId } = useParams<{ agentId: string }>();
  const navigate = useNavigate();
  const [agent, setAgent] = useState<CustomAgent | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!agentId) return;
    agentStudioApi.getAgent(agentId)
      .then(setAgent)
      .catch(err => setError(err.message || "Agent not found"));
  }, [agentId]);

  if (error) {
    return (
      <div className="h-screen flex flex-col items-center justify-center gap-3 text-center">
        <AlertTriangle className="w-8 h-8 text-destructive" />
        <p className="text-sm text-muted-foreground">{error}</p>
        <Button variant="outline" className="gap-2" onClick={() => navigate("/agent-studio")}>
          <ArrowLeft className="w-4 h-4" /> Back to Agent Studio
        </Button>
      </div>
    );
  }

  if (!agent) {
    return (
      <div className="h-screen flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  return <AgentWorkspace agent={agent} />;
}
