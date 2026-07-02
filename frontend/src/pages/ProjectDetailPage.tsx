import { ProjectDetail } from "@/components/projects/ProjectDetail";
import { ErrorBoundary } from "@/components/ErrorBoundary";

const ProjectDetailPage = () => {
  return (
    <ErrorBoundary>
      <ProjectDetail />
    </ErrorBoundary>
  );
};

export default ProjectDetailPage;
