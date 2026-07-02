/**
 * Code Knowledge Fabric Engine — API Client
 * Connects frontend to FastAPI backend
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || '/api';

// ==================== TYPES ====================

export interface Project {
  id: string;
  name: string;
  description?: string;
  domain?: string;
  tags?: string[];
  environment?: string;
  source_type?: string;
  scm_provider?: string;
  scm_repo?: string;
  scm_branch?: string;
  status: string;
  file_count: number;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  mode: 'code' | 'db' | 'system';
  metadata?: any;
  created_at: string;
}

export interface ChatResponse {
  response: string;
  sources: Array<{
    file_path: string;
    content: string;
    score: number;
  }>;
  suggestions?: string[];
  mode: string;
}

export interface Analysis {
  analysis_id: string;
  project_id: string;
  analysis_type: string;
  model: string;
  status: 'pending' | 'in-progress' | 'complete' | 'partial' | 'failed';
  result?: any;
  token_count?: number;
  cost?: number;
  quality_score?: number;
  error_message?: string;
  created_at: string;
}

export interface Insights {
  code_hotspots: Array<{
    file_path: string;
    complexity: number;
    issues: string[];
    recommendation: string;
  }>;
  db_optimizations: Array<{
    query: string;
    issue: string;
    recommendation: string;
    impact: string;
  }>;
  modernization_recommendations: Array<{
    category: string;
    current: string;
    recommended: string;
    effort: string;
    priority: string;
  }>;
  tech_stack_analysis: {
    languages: Record<string, number>;
    frameworks: string[];
    dependencies: string[];
    risks: string[];
  };
}

export interface AnalysisProgress {
  analysis_id: string;
  status: string;
  current_step: number;
  total_steps: number;
  current_section: string;
  completed_sections: string[];
  percent_complete: number;
  message: string;
  eta_seconds?: number | null;  // Estimated time remaining in seconds
}

export interface DashboardStats {
  projects: {
    total: number;
    this_month: number;
  };
  deliverables: {
    total: number;
    today: number;
    this_week: number;
  };
  tokens: {
    total: number;
    today: number;
  };
  cost: {
    total: number;
    today: number;
  };
}

export interface RecentActivityItem {
  id: string;
  type: 'deliverable' | 'project' | 'warning' | 'error' | 'processing' | 'pending';
  title: string;
  project: string;
  project_id: string;
  timestamp: string | null;
  status: string;
  analysis_type: string | null;
}

export interface KnowledgeGraphNode {
  id: string;
  label: string;
  category: string;
  color: string;
  group?: string;
  size?: number;
  chunk_count?: number;
}

export interface KnowledgeGraphEdge {
  source: string;
  target: string;
  weight?: number;
  group?: string;
  category?: string;
}

export interface KnowledgeGraphGroup {
  id: string;
  label: string;
  color: string;
}

// ── Tech Stack Analysis types ──────────────────────────────────────────────────

export interface TechLanguage {
  name: string;
  files: number;
  lines: number;
  percentage: number;
  color: string;
}

export interface ComplexityDistribution {
  low: number;
  medium: number;
  high: number;
  critical: number;
}

export interface ComplexityHotspot {
  file: string;
  full_path: string;
  score: number;
  language: string;
}

export interface ComplexityData {
  average: number;
  distribution: ComplexityDistribution;
  total_files: number;
  hotspots: ComplexityHotspot[];
}

export interface Integration {
  name: string;
  type: string;
  color: string;
  files: number;
  occurrences: number;
  file_names: string[];
}

export interface EntryPoint {
  file: string;
  full_path: string;
  type: string;
  count: number;
  language: string;
}

export interface TechStackData {
  languages: TechLanguage[];
  total_lines: number;
  total_files: number;
  complexity: ComplexityData;
  integrations: Integration[];
  entry_points: EntryPoint[];
}

export interface ProjectFile {
  file_path: string;
  language?: string;
  category?: string;
  chunk_count?: number;
  line_count?: number;
  size_bytes?: number;
  created_at?: string;
}

export interface SupportingDoc {
  file: File;
  type: string;
  priority: string;
}

// ── Artifact Versioning ────────────────────────────────────────────────────────

export interface ArtifactVersion {
  id: string;
  analysis_id: string;
  project_id: string;
  version_num: number;
  model_used: string;
  temperature: number;
  strategy: string;
  content: string;
  quality_score: number;
  judge_score: number;
  grounding_score: number;
  judge_feedback: Record<string, any>;
  token_count: number;
  cost: number;
  is_best: boolean;
  created_at: string;
}

// ── Artifact Comments / Annotations ───────────────────────────────────────────

export interface ArtifactComment {
  id: string;
  analysis_id: string;
  project_id: string;
  parent_id?: string;
  author: string;
  body: string;
  selection_start?: number;
  selection_end?: number;
  selection_text?: string;
  resolved: boolean;
  created_at: string;
  updated_at: string;
}

// ── Global Search ──────────────────────────────────────────────────────────────

export interface SearchResult {
  analysis_id: string;
  project_id: string;
  project_name: string;
  analysis_type: string;
  snippet: string;
  quality_score: number;
  created_at: string;
}

// ── Artifact Health ────────────────────────────────────────────────────────────

export interface ArtifactHealth {
  project_id: string;
  project_name: string;
  total_artifacts: number;
  healthy: number;
  stale: number;
  missing_source: number;
  content_drift: boolean;
  last_updated?: string;
  artifacts: Array<{
    analysis_id: string;
    analysis_type: string;
    status: string;
    health: 'healthy' | 'stale' | 'missing';
    quality_score: number;
    days_old: number;
  }>;
}

// ── Extended Dashboard Stats ───────────────────────────────────────────────────

export interface ExtendedStats {
  avg_quality_score: number;
  trending_type: string;
  cost_trend_30d: Array<{ date: string; cost: number }>;
  top_projects: Array<{ project_id: string; name: string; artifact_count: number }>;
  quality_distribution: Record<string, number>;
}

export interface ProjectCreateData {
  name: string;
  description?: string;
  domain?: string;
  tags?: string;
  environment?: string;
  source_type: 'files' | 'zip' | 'github' | 'scm';
  scm_provider?: string;
  scm_repo?: string;
  scm_branch?: string;
  scm_token?: string;
  files?: File[];
  indexing_mode?: 'initial' | 'append';  // initial = fresh index, append = add to existing
  include_db_introspection?: boolean;
  include_ui_parsing?: boolean;
  supporting_docs?: SupportingDoc[];
  ad_hoc_content?: string;
}

// ==================== API CLIENT ====================

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${this.baseUrl}${endpoint}`;
    
    const response = await fetch(url, {
      ...options,
      headers: {
        ...options.headers,
      },
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
      const detail = Array.isArray(error.detail)
        ? error.detail.map((e: any) => e.msg || JSON.stringify(e)).join('; ')
        : typeof error.detail === 'object'
          ? (error.detail?.message || JSON.stringify(error.detail))
          : (error.detail || `HTTP ${response.status}`);
      throw new Error(detail);
    }

    return response.json();
  }

  // ==================== PROJECT ENDPOINTS ====================

  async createProject(data: ProjectCreateData): Promise<Project> {
    const formData = new FormData();
    formData.append('name', data.name);
    if (data.description) formData.append('description', data.description);
    if (data.domain) formData.append('domain', data.domain);
    if (data.tags) formData.append('tags', data.tags);
    if (data.environment) formData.append('environment', data.environment);
    // Map 'scm' to 'github' for backend compatibility
    const sourceType = data.source_type === 'scm' ? 'github' : data.source_type;
    formData.append('source_type', sourceType);
    if (data.scm_provider) formData.append('scm_provider', data.scm_provider);
    if (data.scm_repo) formData.append('scm_repo', data.scm_repo);
    if (data.scm_branch) formData.append('scm_branch', data.scm_branch);
    if (data.scm_token) formData.append('scm_token', data.scm_token);
    if (data.indexing_mode) formData.append('indexing_mode', data.indexing_mode);
    if (data.include_db_introspection !== undefined) formData.append('include_db_introspection', data.include_db_introspection.toString());
    if (data.include_ui_parsing !== undefined) formData.append('include_ui_parsing', data.include_ui_parsing.toString());
    if (data.ad_hoc_content) formData.append('ad_hoc_content', data.ad_hoc_content);
    
    if (data.files) {
      data.files.forEach((file) => {
        formData.append('files', file);
      });
    }

    // Add supporting documents with metadata
    if (data.supporting_docs) {
      data.supporting_docs.forEach((doc, index) => {
        formData.append('supporting_files', doc.file);
        formData.append('supporting_types', doc.type);
        formData.append('supporting_priorities', doc.priority);
      });
    }

    return this.request<Project>('/projects', {
      method: 'POST',
      body: formData,
    });
  }

  async listProjects(params?: {
    skip?: number;
    limit?: number;
    status?: string;
  }): Promise<Project[]> {
    const queryParams = new URLSearchParams();
    if (params?.skip !== undefined) queryParams.append('skip', params.skip.toString());
    if (params?.limit !== undefined) queryParams.append('limit', params.limit.toString());
    if (params?.status) queryParams.append('status', params.status);

    const query = queryParams.toString();
    return this.request<Project[]>(`/projects${query ? `?${query}` : ''}`);
  }

  async getProject(projectId: string): Promise<Project> {
    return this.request<Project>(`/projects/${projectId}`);
  }

  async deleteProject(projectId: string): Promise<{ message: string }> {
    return this.request<{ message: string }>(`/projects/${projectId}`, {
      method: 'DELETE',
    });
  }

  async addFilesToProject(
    projectId: string,
    files: File[],
    options?: {
      supportingDocs?: SupportingDoc[];
      adHocContent?: string;
      uploadToken?: string;
      duplicateActions?: Record<string, 'skip' | 'replace' | 'version'>;
    }
  ): Promise<{
    message: string;
    project_id: string;
    files_queued: number;
    rejected_files?: Array<{ filename: string; reason: string; code: string }>;
    duplicate_files?: Array<{ filename: string; duplicate: { scope: string; existing_file: string; other_project_id?: string; warning?: string } }>;
  }> {
    const formData = new FormData();
    files.forEach((file) => formData.append('files', file));

    if (options?.supportingDocs) {
      options.supportingDocs.forEach((doc) => {
        formData.append('supporting_files', doc.file);
        formData.append('supporting_types', doc.type);
        formData.append('supporting_priorities', doc.priority);
      });
    }
    if (options?.adHocContent) formData.append('ad_hoc_content', options.adHocContent);
    if (options?.duplicateActions) {
      formData.append('duplicate_actions', JSON.stringify(options.duplicateActions));
    }

    const headers: Record<string, string> = {};
    if (options?.uploadToken) headers['X-Upload-Token'] = options.uploadToken;

    return this.request(
      `/projects/${projectId}/files`,
      { method: 'POST', body: formData, headers }
    );
  }

  // ==================== CHAT ENDPOINTS ====================

  async sendChatMessage(
    projectId: string,
    message: string,
    mode: 'code' | 'db' | 'system' = 'system',
    context?: any
  ): Promise<ChatResponse> {
    return this.request<ChatResponse>('/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        project_id: projectId,
        message,
        mode,
        context,
      }),
    });
  }

  async getChatHistory(
    projectId: string,
    limit: number = 50
  ): Promise<ChatMessage[]> {
    return this.request<ChatMessage[]>(
      `/projects/${projectId}/chat-history?limit=${limit}`
    );
  }

  // ==================== ANALYSIS ENDPOINTS ====================

  async runAnalysis(
    projectId: string,
    analysisType: string,
    model: string = 'gpt-4.1-mini',
    options?: any
  ): Promise<Analysis> {
    return this.request<Analysis>('/analyze', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        project_id: projectId,
        analysis_type: analysisType,
        model,
        options,
      }),
    });
  }

  async listAnalyses(
    projectId: string,
    analysisType?: string
  ): Promise<Analysis[]> {
    const query = analysisType ? `?analysis_type=${analysisType}` : '';
    return this.request<Analysis[]>(`/projects/${projectId}/analyses${query}`);
  }

  async getAnalysis(analysisId: string): Promise<Analysis> {
    return this.request<Analysis>(`/analyses/${analysisId}`);
  }

  async regenerateAnalysis(
    analysisId: string,
    model: string = 'gpt-4o',
    options?: { qualityLoop?: boolean; maxRuns?: number; targetScore?: number; audience?: string }
  ): Promise<Analysis> {
    const qualityLoop = options?.qualityLoop ?? true;
    const maxRuns = options?.maxRuns ?? 5;
    const targetScore = options?.targetScore ?? 90;
    const audienceParam = options?.audience ? `&audience=${options.audience}` : '';
    return this.request<Analysis>(
      `/analyses/${analysisId}/regenerate?model=${model}&quality_loop=${qualityLoop}&max_runs=${maxRuns}&target_score=${targetScore}${audienceParam}`,
      { method: 'POST' }
    );
  }

  async submitSmeFeedback(
    projectId: string,
    analysisId: string,
    feedback: string,
    rating?: number
  ): Promise<{ message: string }> {
    return this.request<{ message: string }>(
      `/projects/${projectId}/analyses/${analysisId}/feedback`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ feedback, rating }),
      }
    );
  }

  async getAnalysisProgress(analysisId: string): Promise<AnalysisProgress> {
    return this.request<AnalysisProgress>(`/analyses/${analysisId}/progress`);
  }

  async downloadAnalysis(
    analysisId: string,
    format: 'word' | 'markdown' | 'html' = 'word'
  ): Promise<{ blob: Blob; filename: string }> {
    const url = `${this.baseUrl}/analyses/${analysisId}/download?format=${format}`;
    const response = await fetch(url);

    if (!response.ok) {
      const detail = await response.text().catch(() => response.statusText);
      throw new Error(`Download failed: ${detail}`);
    }

    const blob = await response.blob();
    // Extract filename from Content-Disposition header
    const disposition = response.headers.get('Content-Disposition') ?? '';
    const match = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
    const ext = format === 'word' ? 'docx' : format === 'html' ? 'html' : 'md';
    const filename = match ? match[1].replace(/['"]/g, '') : `document.${ext}`;
    return { blob, filename };
  }

  // ==================== INSIGHTS ENDPOINTS ====================

  async getInsights(projectId: string): Promise<Insights> {
    return this.request<Insights>(`/projects/${projectId}/insights`);
  }

  async getKnowledgeGraph(
    projectId: string,
    maxNodes = 80
  ): Promise<{ nodes: KnowledgeGraphNode[]; edges: KnowledgeGraphEdge[]; groups: KnowledgeGraphGroup[] }> {
    return this.request(`/projects/${projectId}/knowledge-graph?max_nodes=${maxNodes}`);
  }

  async getTechStack(projectId: string): Promise<TechStackData> {
    return this.request<TechStackData>(`/projects/${projectId}/tech-stack`);
  }

  async getProjectFiles(projectId: string): Promise<ProjectFile[]> {
    const data = await this.request<ProjectFile[] | { files: ProjectFile[] }>(`/projects/${projectId}/files`);
    return Array.isArray(data) ? data : (data as any).files ?? [];
  }

  // ==================== DIAGRAM ENDPOINTS ====================

  async generateArchitectureDiagram(projectId: string): Promise<{
    diagram_type: string;
    format: string;
    diagram: string;
    preview_url?: string;
  }> {
    return this.request(`/projects/${projectId}/diagrams/architecture`, {
      method: 'POST',
    });
  }

  async generateDatabaseDiagram(projectId: string): Promise<{
    diagram_type: string;
    format: string;
    diagram: string;
    preview_url?: string;
  }> {
    return this.request(`/projects/${projectId}/diagrams/database`, {
      method: 'POST',
    });
  }

  // ==================== HEALTH CHECK ====================

  async healthCheck(): Promise<{
    status: string;
    timestamp: string;
    services: Record<string, string>;
  }> {
    return this.request('/health');
  }

  // ==================== STATS ENDPOINT ====================

  async getStats(): Promise<DashboardStats> {
    return this.request<DashboardStats>('/stats');
  }

  // ==================== RECENT ACTIVITY ENDPOINT ====================

  async getRecentActivity(limit: number = 10): Promise<RecentActivityItem[]> {
    return this.request<RecentActivityItem[]>(`/recent-activity?limit=${limit}`);
  }

  // ==================== ARTIFACT VERSIONING ====================

  async getVersions(analysisId: string): Promise<ArtifactVersion[]> {
    return this.request<ArtifactVersion[]>(`/analyses/${analysisId}/versions`);
  }

  async getVersionContent(analysisId: string, versionNum: number): Promise<{ content: string }> {
    return this.request<{ content: string }>(
      `/analyses/${analysisId}/versions/${versionNum}/content`
    );
  }

  async getDiff(analysisId: string, v1: number, v2: number): Promise<{ diff: string; v1: number; v2: number }> {
    return this.request(`/analyses/${analysisId}/diff?v1=${v1}&v2=${v2}`);
  }

  async rollback(analysisId: string, versionNum: number): Promise<{ message: string }> {
    return this.request<{ message: string }>(`/analyses/${analysisId}/rollback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ version_num: versionNum }),
    });
  }

  // ==================== COMMENTS / ANNOTATIONS ====================

  async getComments(analysisId: string): Promise<ArtifactComment[]> {
    return this.request<ArtifactComment[]>(`/analyses/${analysisId}/comments`);
  }

  async addComment(
    analysisId: string,
    body: string,
    opts?: { author?: string; selection_start?: number; selection_end?: number; selection_text?: string; parent_id?: string }
  ): Promise<ArtifactComment> {
    return this.request<ArtifactComment>(`/analyses/${analysisId}/comments`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ body, ...opts }),
    });
  }

  async updateComment(
    analysisId: string,
    commentId: string,
    updates: { body?: string; resolved?: boolean }
  ): Promise<ArtifactComment> {
    return this.request<ArtifactComment>(`/analyses/${analysisId}/comments/${commentId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    });
  }

  async deleteComment(analysisId: string, commentId: string): Promise<void> {
    await this.request(`/analyses/${analysisId}/comments/${commentId}`, { method: 'DELETE' });
  }

  // ==================== GLOBAL SEARCH ====================

  async search(query: string, projectId?: string): Promise<SearchResult[]> {
    const params = new URLSearchParams({ q: query });
    if (projectId) params.append('project_id', projectId);
    return this.request<SearchResult[]>(`/search?${params}`);
  }

  // ==================== EXPORT PACKAGE ====================

  async exportPackage(projectId: string): Promise<{ blob: Blob; filename: string }> {
    const url = `${this.baseUrl}/projects/${projectId}/export-package`;
    const response = await fetch(url);
    if (!response.ok) throw new Error(`Export failed: ${response.statusText}`);
    const blob = await response.blob();
    const disposition = response.headers.get('Content-Disposition') ?? '';
    const match = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
    const filename = match ? match[1].replace(/['"]/g, '') : `export_${projectId}.zip`;
    return { blob, filename };
  }

  // ==================== ARTIFACT HEALTH ====================

  async getArtifactHealth(projectId: string): Promise<ArtifactHealth> {
    return this.request<ArtifactHealth>(`/projects/${projectId}/artifact-health`);
  }

  // ==================== EXTENDED STATS ====================

  async getExtendedStats(): Promise<ExtendedStats> {
    return this.request<ExtendedStats>('/stats/extended');
  }
}

// ==================== SINGLETON EXPORT ====================

export const api = new ApiClient(API_BASE_URL);

// ==================== AGENT STUDIO TYPES ====================

export interface PipelineStep {
  name: string;
  icon: string;
  role: string;
  system_prompt: string;
  task: string;
}

export interface CustomAgent {
  id: string;
  name: string;
  description?: string;
  objective: string;
  is_template: boolean;
  is_shared: boolean;
  system_prompt: string;
  sections: string[];
  specialist_prompt: string;
  judge_criteria?: string;
  rag_keywords: string[];
  rag_strategy: string;
  pipeline_shape: string;
  pipeline_steps?: PipelineStep[];
  allowed_tools: string[];
  model: string;
  temperature: number;
  max_tokens: number;
  status: string;
  model_used_for_generation?: string;
  created_at: string;
  updated_at: string;
}

export interface CustomAgentDraft {
  agent_name?: string;
  agent_description?: string;
  system_prompt: string;
  sections: string[];
  specialist_prompt: string;
  judge_criteria: string;
  rag_keywords: string[];
  rag_strategy: string;
  pipeline_shape: string;
  pipeline_steps: PipelineStep[];
  generation_model: string;
  objective: string;
}

export interface AgentRun {
  id: string;
  custom_agent_id: string;
  analysis_id: string;
  project_id: string;
  status: string;
  created_at: string;
  agent_name?: string;
  agent_description?: string;
  judge_score?: number;
  analysis_status?: string;
  model_used?: string;
}

export interface CustomAgentCreate {
  name: string;
  description?: string;
  objective: string;
  system_prompt: string;
  sections: string[];
  specialist_prompt: string;
  judge_criteria?: string;
  rag_keywords?: string[];
  rag_strategy?: string;
  pipeline_shape?: string;
  pipeline_steps?: PipelineStep[];
  allowed_tools?: string[];
  model?: string;
  temperature?: number;
  max_tokens?: number;
  status?: string;
  is_shared?: boolean;
}

export interface AgentTool {
  name: string;
  description?: string;
  input_schema?: Record<string, any>;
  created_at: string;
}

export interface AgentDocument {
  id: string;
  custom_agent_id: string;
  project_id?: string;
  file_name: string;
  file_type?: string;
  metadata?: Record<string, any>;
  chunk_count: number;
  index_status: string;
  created_at: string;
}

export interface ChatTurn {
  role: 'user' | 'assistant';
  content: string;
}

export interface AgentExecuteRequest {
  query: string;
  mode?: 'standalone' | 'pipeline';
  project_id?: string;
  model?: string;
  temperature?: number;
  max_tokens?: number;
  allowed_tools?: string[];
  kb_k?: number;
  history?: ChatTurn[];
  options?: Record<string, any>;
}

export interface AgentExecuteResponse {
  execution_id: string;
  agent_id: string;
  mode: string;
  status: string;
  response?: string;
  sources: Array<Record<string, any>>;
  tools_used: Array<Record<string, any>>;
  token_count?: number;
  cost?: number;
  latency_ms?: number;
  model?: string;
  analysis_id?: string;
  error_message?: string;
  created_at: string;
}

export interface AgentExecution {
  id: string;
  custom_agent_id: string;
  user_id: string;
  project_id?: string;
  mode: string;
  query: string;
  response?: string;
  status: string;
  tools_used: Array<Record<string, any>>;
  sources: Array<Record<string, any>>;
  token_count?: number;
  cost?: number;
  latency_ms?: number;
  created_at: string;
}

// ==================== PROVIDER MODELS ====================

export interface ModelOption {
  value: string;
  label: string;
}

export async function getAvailableModels(): Promise<ModelOption[]> {
  const res = await fetch(`${API_BASE_URL}/llm-provider/models`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.models ?? [];
}

// ==================== AGENT STUDIO API ====================

export const agentStudioApi = {
  generatePrompt: async (objective: string, model = 'gpt-4o'): Promise<CustomAgentDraft> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ objective, model }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to generate agent prompt');
    }
    return res.json();
  },

  listAgents: async (includeTemplates = true): Promise<CustomAgent[]> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents?include_templates=${includeTemplates}`);
    if (!res.ok) throw new Error('Failed to load agents');
    return res.json();
  },

  listTemplates: async (): Promise<CustomAgent[]> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/templates`);
    if (!res.ok) throw new Error('Failed to load templates');
    return res.json();
  },

  getAgent: async (agentId: string): Promise<CustomAgent> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}`);
    if (!res.ok) throw new Error('Agent not found');
    return res.json();
  },

  saveAgent: async (data: CustomAgentCreate): Promise<CustomAgent> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to save agent');
    }
    return res.json();
  },

  updateAgent: async (agentId: string, updates: Partial<CustomAgentCreate>): Promise<CustomAgent> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to update agent');
    }
    return res.json();
  },

  deleteAgent: async (agentId: string): Promise<void> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}`, { method: 'DELETE' });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to delete agent');
    }
  },

  duplicateAgent: async (agentId: string): Promise<CustomAgent> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}/duplicate`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to duplicate agent');
    return res.json();
  },

  runAgent: async (
    agentId: string,
    projectId: string,
    model = 'gpt-4o',
    options?: Record<string, any>,
    temperature?: number,
    maxTokens?: number,
    allowedTools?: string[],
    taskQuery?: string,
  ): Promise<{ analysis_id: string; project_id: string; status: string; message: string }> => {
    const payload: Record<string, any> = {
      project_id: projectId,
      model,
      options,
    };
    if (temperature !== undefined) payload.temperature = temperature;
    if (maxTokens !== undefined) payload.max_tokens = maxTokens;
    if (allowedTools !== undefined) payload.allowed_tools = allowedTools;
    if (taskQuery !== undefined) payload.task_query = taskQuery;

    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to start agent run');
    }
    return res.json();
  },

  getProjectRuns: async (projectId: string): Promise<AgentRun[]> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/projects/${projectId}/runs`);
    if (!res.ok) throw new Error('Failed to load agent runs');
    return res.json();
  },

  // ── Unified execution (standalone query→response, or async pipeline) ─────────
  executeAgent: async (agentId: string, req: AgentExecuteRequest): Promise<AgentExecuteResponse> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}/execute`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: 'standalone', ...req }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Agent execution failed');
    }
    return res.json();
  },

  // Export an agent reply (markdown) to a downloadable file (pdf/word/txt/md)
  exportContent: async (
    content: string,
    title: string,
    format: 'pdf' | 'word' | 'txt' | 'md',
  ): Promise<Blob> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/export`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content, title, format }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Export failed');
    }
    return res.blob();
  },

  getHistory: async (agentId: string, limit = 50): Promise<AgentExecution[]> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}/history?limit=${limit}`);
    if (!res.ok) throw new Error('Failed to load execution history');
    return res.json();
  },

  listTools: async (): Promise<AgentTool[]> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/tools`);
    if (!res.ok) throw new Error('Failed to load tools');
    return res.json();
  },

  listDocuments: async (agentId: string): Promise<AgentDocument[]> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}/documents`);
    if (!res.ok) throw new Error('Failed to load documents');
    return res.json();
  },

  uploadDocument: async (agentId: string, file: File, projectId?: string): Promise<AgentDocument> => {
    const form = new FormData();
    form.append('file', file);
    if (projectId) form.append('project_id', projectId);
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}/documents`, {
      method: 'POST',
      body: form,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Upload failed');
    }
    return res.json();
  },

  deleteDocument: async (agentId: string, documentId: string): Promise<void> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/agents/${agentId}/documents/${documentId}`, {
      method: 'DELETE',
    });
    if (!res.ok) throw new Error('Failed to delete document');
  },

  downloadRun: async (analysisId: string, format: 'word' | 'markdown' | 'html' = 'word'): Promise<Blob> => {
    const res = await fetch(`${API_BASE_URL}/agent-studio/analyses/${analysisId}/download?format=${format}`);
    if (!res.ok) throw new Error('Download failed');
    return res.blob();
  },
};

// ==================== HELPER FUNCTIONS ====================

export const downloadFile = (blob: Blob, filename: string) => {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
};
