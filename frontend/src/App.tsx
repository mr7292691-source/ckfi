import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import Index from "./pages/Index";
import NotFound from "./pages/NotFound";
import NewProject from "./pages/NewProject";
import ProjectDetailPage from "./pages/ProjectDetailPage";
import ResourcesPage from "./pages/ResourcesPage";
import AgentStudioPage from "./pages/AgentStudioPage";
import AgentWorkspacePage from "./pages/AgentWorkspacePage";
import { GlobalSearch } from "./components/GlobalSearch";
import { OnboardingWizard } from "./components/OnboardingWizard";

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <BrowserRouter>
        {/* Global overlays — mounted once, available on every page */}
        <GlobalSearch />
        <OnboardingWizard />
        <Routes>
          <Route path="/" element={<Index />} />
          <Route path="/projects/new" element={<NewProject />} />
          <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
          <Route path="/resources" element={<ResourcesPage />} />
          <Route path="/agent-studio" element={<AgentStudioPage />} />
          <Route path="/agent-studio/:agentId" element={<AgentWorkspacePage />} />
          {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
