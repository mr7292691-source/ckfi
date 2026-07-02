import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Button } from "@/components/ui/button";
import { CheckCircle2, Clock, FileCode, XCircle, Loader2, Upload, Plus, X, File as FileIcon, Layers, RefreshCw, Terminal, AlertTriangle, SkipForward, Replace, GitBranch } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Project, ProjectFile, api } from "@/lib/api";
import { useRef, useState, useEffect, useCallback } from "react";
import { useToast } from "@/hooks/use-toast";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";

interface OverviewTabProps {
  project: Project;
  onProjectUpdate?: () => void;
}

// All supported file extensions
const CODE_FILE_EXTENSIONS = [
  ".py",".js",".jsx",".ts",".tsx",".vue",".svelte",
  ".java",".kt",".scala",".groovy",".jsp",
  ".cs",".vb",".aspx",".ascx",".cshtml",".razor",".csproj",".sln",
  ".c",".h",".cpp",".hpp",".go",".rs",".swift",".rb",".php",".pl",
  ".cob",".cbl",".cpy",".cobol",
  ".tal",".tacl",".macro",
  ".rpg",".rpgle",".sqlrpgle",".clle",".clp",
  ".jcl",".pli",".pl1",
  ".abap",".prog",
  ".sql",".ddl",".dml",".prc",".pkb",".pks",
  ".wsdl",".xsd",".xsl",".xslt",
  ".json",".yaml",".yml",".xml",".toml",".ini",".conf",".env",".properties",
  ".sh",".bash",".ps1",".bat",".cmd",
  ".tf",".bicep",".dockerfile",".makefile",
  ".pdf",".docx",".doc",".pptx",".rtf",".txt",".log",".transcript",
  ".md",".rst",".adoc",
].join(",");

const getFileIcon = (filename: string) => {
  const ext = filename.split('.').pop()?.toLowerCase();
  const codeExts = ['py', 'js', 'ts', 'tsx', 'jsx', 'java', 'cs', 'cpp', 'c', 'go', 'rb', 'php', 'swift', 'kt', 'rs'];
  return codeExts.includes(ext || '') ? FileCode : FileIcon;
};

const formatFileSize = (bytes: number) => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

const CATEGORY_COLOR_MAP: Record<string, string> = {
  backend: "bg-cyan-400/10 text-cyan-400 border-cyan-400/30",
  frontend: "bg-violet-400/10 text-violet-400 border-violet-400/30",
  database: "bg-green-400/10 text-green-400 border-green-400/30",
  documentation: "bg-orange-400/10 text-orange-400 border-orange-400/30",
};

type DuplicateFile = {
  filename: string;
  duplicate: { scope: string; existing_file: string; other_project_id?: string; warning?: string };
};
type DuplicateAction = 'skip' | 'replace' | 'version';

export const OverviewTab = ({ project, onProjectUpdate }: OverviewTabProps) => {
  const [isUploading, setIsUploading] = useState(false);
  const [showUploadDialog, setShowUploadDialog] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [projectFiles, setProjectFiles] = useState<ProjectFile[]>([]);
  const [filesLoading, setFilesLoading] = useState(false);
  const [reindexing, setReindexing] = useState(false);
  const [logLines, setLogLines] = useState<string[]>([]);
  const logRef = useRef<HTMLDivElement>(null);
  const logPollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const { toast } = useToast();

  // Duplicate handling state
  const [duplicateFiles, setDuplicateFiles] = useState<DuplicateFile[]>([]);
  const [duplicateActions, setDuplicateActions] = useState<Record<string, DuplicateAction>>({});
  const [showDuplicateDialog, setShowDuplicateDialog] = useState(false);

  // Poll processing log while project is pending/processing
  const isProcessing = project.status === "pending" || project.status === "processing";

  useEffect(() => {
    if (isProcessing) {
      const poll = async () => {
        try {
          const res = await fetch(`/api/projects/${project.id}/processing-log`);
          if (res.ok) {
            const data = await res.json();
            setLogLines(data.lines || []);
          }
        } catch { /* ignore */ }
      };
      poll();
      logPollRef.current = setInterval(poll, 1500);
    } else {
      if (logPollRef.current) { clearInterval(logPollRef.current); logPollRef.current = null; }
      // Fetch final log once when done
      fetch(`/api/projects/${project.id}/processing-log`)
        .then(r => r.json()).then(d => setLogLines(d.lines || [])).catch(() => {});
    }
    return () => { if (logPollRef.current) clearInterval(logPollRef.current); };
  }, [project.id, project.status]);

  // Auto-scroll log to bottom
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logLines]);

  useEffect(() => {
    // Load files whenever the project is ready or has a file_count > 0
    if (project.status === "ready" || project.file_count > 0) {
      loadProjectFiles();
    }
  }, [project.id, project.status, project.file_count]);

  const loadProjectFiles = async () => {
    setFilesLoading(true);
    try {
      const data = await api.getProjectFiles(project.id);
      setProjectFiles(Array.isArray(data) ? data : []);
    } catch {
      // non-critical; silently ignore
    } finally {
      setFilesLoading(false);
    }
  };
  const getStatusIcon = () => {
    switch (project.status) {
      case 'ready':
        return <CheckCircle2 className="w-5 h-5 text-success" />;
      case 'processing':
        return <Loader2 className="w-5 h-5 text-primary animate-spin" />;
      case 'failed':
        return <XCircle className="w-5 h-5 text-destructive" />;
      default:
        return <Clock className="w-5 h-5 text-muted-foreground" />;
    }
  };

  const getStatusColor = () => {
    switch (project.status) {
      case 'ready':
        return 'bg-success/10 text-success';
      case 'processing':
        return 'bg-primary/10 text-primary';
      case 'failed':
        return 'bg-destructive/10 text-destructive';
      default:
        return 'bg-muted text-muted-foreground';
    }
  };

  const getProgress = () => {
    switch (project.status) {
      case 'ready':
        return 100;
      case 'processing':
        return 50;
      case 'failed':
        return 0;
      default:
        return 10;
    }
  };

  const handleReindex = async () => {
    setReindexing(true);
    try {
      const res = await fetch(`/api/projects/${project.id}/reindex`, { method: "POST" });
      const data = await res.json();
      toast({
        title: "Reindexing Started",
        description: data.message,
      });
      setTimeout(() => {
        loadProjectFiles();
        if (onProjectUpdate) onProjectUpdate();
      }, 3000);
    } catch {
      toast({ title: "Error", description: "Failed to start reindexing", variant: "destructive" });
    } finally {
      setReindexing(false);
    }
  };

  const handleAddFiles = () => {
    setShowUploadDialog(true);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    
    const newFiles = Array.from(files);
    const existingNames = new Set(selectedFiles.map(f => f.name));
    const uniqueNewFiles = newFiles.filter(f => !existingNames.has(f.name));
    setSelectedFiles(prev => [...prev, ...uniqueNewFiles]);
    
    // Reset input
    e.target.value = '';
  };

  const removeFile = (index: number) => {
    setSelectedFiles(prev => {
      const newFiles = [...prev];
      newFiles.splice(index, 1);
      return newFiles;
    });
  };

  const handleUploadFiles = async (resolvedDuplicateActions?: Record<string, DuplicateAction>) => {
    if (selectedFiles.length === 0) return;

    setIsUploading(true);
    try {
      const result = await api.addFilesToProject(project.id, selectedFiles, {
        duplicateActions: resolvedDuplicateActions,
      });

      // Handle duplicates that need user decision
      if (result.duplicate_files && result.duplicate_files.length > 0 && (result.files_queued ?? 0) === 0) {
        setDuplicateFiles(result.duplicate_files);
        const defaults: Record<string, DuplicateAction> = {};
        result.duplicate_files.forEach(d => { defaults[d.filename] = 'skip'; });
        setDuplicateActions(defaults);
        setShowDuplicateDialog(true);
        return;
      }

      // Show results
      const queued = result.files_queued ?? 0;
      const rejected = result.rejected_files ?? [];
      const dupeWarnings = result.duplicate_files ?? [];

      let description = `${queued} file(s) queued for indexing.`;
      if (rejected.length > 0) description += ` ${rejected.length} file(s) rejected.`;
      if (dupeWarnings.length > 0) description += ` ${dupeWarnings.length} file(s) are in another project (cross-project share warning).`;

      toast({ title: queued > 0 ? "Files Added" : "No Files Added", description });

      if (rejected.length > 0) {
        rejected.forEach(r => toast({
          title: `Rejected: ${r.filename}`,
          description: r.reason,
          variant: "destructive",
        }));
      }

      if (queued > 0) {
        setShowUploadDialog(false);
        setShowDuplicateDialog(false);
        setSelectedFiles([]);
        setDuplicateFiles([]);
        setDuplicateActions({});
        if (onProjectUpdate) onProjectUpdate();
      }
    } catch (error: any) {
      console.error('Error adding files:', error);
      toast({
        title: "Error",
        description: error?.message || "Failed to add files",
        variant: "destructive",
      });
    } finally {
      setIsUploading(false);
    }
  };

  const handleDuplicateResolution = () => {
    setShowDuplicateDialog(false);
    handleUploadFiles(duplicateActions);
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    const fileArray = Array.from(files);
    // Stage in dialog for duplicate resolution flow
    setSelectedFiles(fileArray);
    setShowUploadDialog(true);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  return (
    <div className="space-y-6">
      {/* Hidden file input for quick upload */}
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileChange}
        multiple
        className="hidden"
        accept={CODE_FILE_EXTENSIONS}
      />

      {/* Upload Files Dialog */}
      <Dialog open={showUploadDialog} onOpenChange={setShowUploadDialog}>
        <DialogContent className="sm:max-w-[500px]">
          <DialogHeader>
            <DialogTitle>Add Files to Project</DialogTitle>
            <DialogDescription>
              Select code files to add to the project's knowledge base. These will be analyzed and indexed.
            </DialogDescription>
          </DialogHeader>
          
          <div className="space-y-4 py-4">
            <div className="p-4 border-2 border-dashed rounded-lg hover:border-primary transition-colors">
              <Input
                type="file"
                multiple
                accept={CODE_FILE_EXTENSIONS}
                onChange={handleFileSelect}
                className="cursor-pointer"
              />
              <p className="text-xs text-muted-foreground mt-2">
                Supported: .py, .js, .ts, .java, .cs, .sql, .json, .xml, .yaml, .md, etc.
              </p>
            </div>
            
            {selectedFiles.length > 0 && (
              <div className="border rounded-lg">
                <div className="flex items-center justify-between p-2 border-b bg-muted/50">
                  <span className="text-sm font-medium">
                    {selectedFiles.length} file(s) selected
                  </span>
                  <Button 
                    variant="ghost" 
                    size="sm" 
                    onClick={() => setSelectedFiles([])}
                    className="text-destructive hover:text-destructive h-7 text-xs"
                  >
                    Clear All
                  </Button>
                </div>
                <ScrollArea className="max-h-[200px]">
                  <div className="p-2 space-y-1">
                    {selectedFiles.map((file, idx) => {
                      const IconComponent = getFileIcon(file.name);
                      return (
                        <div 
                          key={idx} 
                          className="flex items-center justify-between p-2 rounded hover:bg-muted/50 group"
                        >
                          <div className="flex items-center gap-2 min-w-0 flex-1">
                            <IconComponent className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                            <span className="text-sm truncate">{file.name}</span>
                            <Badge variant="outline" className="text-xs flex-shrink-0">
                              {formatFileSize(file.size)}
                            </Badge>
                          </div>
                          <Button 
                            variant="ghost" 
                            size="sm" 
                            onClick={() => removeFile(idx)}
                            className="opacity-0 group-hover:opacity-100 h-6 w-6 p-0"
                          >
                            <X className="h-3 w-3" />
                          </Button>
                        </div>
                      );
                    })}
                  </div>
                </ScrollArea>
              </div>
            )}
          </div>
          
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowUploadDialog(false)}>
              Cancel
            </Button>
            <Button
              onClick={() => handleUploadFiles()}
              disabled={selectedFiles.length === 0 || isUploading}
              className="gradient-primary"
            >
              {isUploading ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Uploading...
                </>
              ) : (
                <>
                  <Upload className="w-4 h-4 mr-2" />
                  Add {selectedFiles.length} File(s)
                </>
              )}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Duplicate Resolution Dialog */}
      <Dialog open={showDuplicateDialog} onOpenChange={setShowDuplicateDialog}>
        <DialogContent className="sm:max-w-[520px]">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-amber-400" />
              Duplicate Files Detected
            </DialogTitle>
            <DialogDescription>
              The following files already exist in this project. Choose an action for each.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 max-h-80 overflow-y-auto py-2">
            {duplicateFiles.map((dup) => (
              <div key={dup.filename} className="border rounded-lg p-3 space-y-2">
                <div className="flex items-center gap-2">
                  <FileIcon className="w-4 h-4 text-muted-foreground shrink-0" />
                  <span className="text-sm font-medium truncate flex-1">{dup.filename}</span>
                  {dup.duplicate.scope === 'cross_project' && (
                    <span className="text-xs text-amber-400 shrink-0">⚠ Other project</span>
                  )}
                </div>
                <p className="text-xs text-muted-foreground">
                  {dup.duplicate.scope === 'same_project'
                    ? `Already exists as "${dup.duplicate.existing_file}" (version ${(dup.duplicate as any).existing_version || 1})`
                    : dup.duplicate.warning || 'Exists in another project'}
                </p>
                <div className="flex gap-2">
                  {(['skip', 'replace', 'version'] as DuplicateAction[]).map(action => (
                    <Button
                      key={action}
                      size="sm"
                      variant={duplicateActions[dup.filename] === action ? 'default' : 'outline'}
                      className="flex-1 h-7 text-xs gap-1"
                      onClick={() => setDuplicateActions(prev => ({ ...prev, [dup.filename]: action }))}
                    >
                      {action === 'skip' && <SkipForward className="w-3 h-3" />}
                      {action === 'replace' && <Replace className="w-3 h-3" />}
                      {action === 'version' && <GitBranch className="w-3 h-3" />}
                      {action === 'skip' ? 'Skip' : action === 'replace' ? 'Replace' : 'Keep Both'}
                    </Button>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowDuplicateDialog(false)}>Cancel</Button>
            <Button onClick={handleDuplicateResolution} disabled={isUploading} className="gap-1">
              {isUploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
              Apply & Upload
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Project Info Card */}
      <Card className="p-6 shadow-medium">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">Project Information</h3>
          <div className="flex gap-2">
            <Button
              onClick={handleReindex}
              variant="outline"
              size="sm"
              disabled={reindexing || project.status === 'processing'}
              title="Re-run vector indexing from already-stored chunks"
            >
              {reindexing ? (
                <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Reindexing...</>
              ) : (
                <><RefreshCw className="w-4 h-4 mr-2" />Reindex</>
              )}
            </Button>
            <Button
              onClick={handleAddFiles}
              variant="outline"
              size="sm"
              disabled={isUploading || project.status === 'processing'}
            >
              {isUploading ? (
                <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Uploading...</>
              ) : (
                <><Plus className="w-4 h-4 mr-2" />Add Files</>
              )}
            </Button>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <p className="text-sm text-muted-foreground mb-1">Status</p>
            <div className="flex items-center gap-2">
              {getStatusIcon()}
              <Badge className={getStatusColor()}>
                {project.status.toUpperCase()}
              </Badge>
            </div>
          </div>
          <div>
            <p className="text-sm text-muted-foreground mb-1">Files Processed</p>
            <p className="text-lg font-semibold">{project.file_count}</p>
          </div>
          {project.domain && (
            <div>
              <p className="text-sm text-muted-foreground mb-1">Domain</p>
              <p className="text-lg font-semibold">{project.domain}</p>
            </div>
          )}
          {project.environment && (
            <div>
              <p className="text-sm text-muted-foreground mb-1">Environment</p>
              <p className="text-lg font-semibold">{project.environment}</p>
            </div>
          )}
          {project.source_type && (
            <div>
              <p className="text-sm text-muted-foreground mb-1">Source Type</p>
              <p className="text-lg font-semibold">{project.source_type.toUpperCase()}</p>
            </div>
          )}
          {project.scm_repo && (
            <div>
              <p className="text-sm text-muted-foreground mb-1">Repository</p>
              <p className="text-lg font-semibold truncate">{project.scm_repo}</p>
            </div>
          )}
        </div>
        {project.tags && project.tags.length > 0 && (
          <div className="mt-4">
            <p className="text-sm text-muted-foreground mb-2">Tags</p>
            <div className="flex flex-wrap gap-2">
              {project.tags.map((tag, idx) => (
                <Badge key={idx} variant="outline">{tag}</Badge>
              ))}
            </div>
          </div>
        )}
      </Card>

      <Card className="p-6 shadow-medium">
        <h3 className="text-lg font-semibold mb-4">Processing Status</h3>
        <div className="space-y-4">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-medium">Overall Completion</span>
              <span className="text-sm text-muted-foreground">{getProgress()}%</span>
            </div>
            <Progress value={getProgress()} className="h-3" />
          </div>
        </div>
      </Card>

      {/* Live Processing Log */}
      {logLines.length > 0 && (
        <Card className="p-6 shadow-medium">
          <h3 className="text-lg font-semibold mb-3 flex items-center gap-2">
            <Terminal className="w-5 h-5 text-primary" />
            Processing Log
            {isProcessing && <Loader2 className="w-4 h-4 animate-spin text-primary ml-1" />}
          </h3>
          <div
            ref={logRef}
            className="bg-black/80 rounded-lg p-3 font-mono text-xs text-green-400 max-h-64 overflow-y-auto space-y-0.5"
          >
            {logLines.map((line, i) => (
              <div key={i} className={line.includes("ERROR") || line.includes("❌") ? "text-red-400" : line.includes("✅") || line.includes("DONE") ? "text-cyan-400" : line.includes("SKIP") ? "text-yellow-400" : "text-green-400"}>
                {line}
              </div>
            ))}
            {isProcessing && <div className="text-green-400 animate-pulse">▌</div>}
          </div>
        </Card>
      )}

      <Card className="p-6 shadow-medium">
        <h3 className="text-lg font-semibold mb-4">Timeline</h3>
        <div className="space-y-3">
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">Created</span>
            <span className="font-medium">{new Date(project.created_at).toLocaleString()}</span>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">Last Updated</span>
            <span className="font-medium">{new Date(project.updated_at).toLocaleString()}</span>
          </div>
        </div>
      </Card>

      {/* Uploaded & Indexed Files */}
      {(project.status === "ready" || projectFiles.length > 0) && (
        <Card className="p-6 shadow-medium">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-semibold flex items-center gap-2">
              <Layers className="w-5 h-5 text-primary" />
              Indexed Files
            </h3>
            {filesLoading && <Loader2 className="w-4 h-4 animate-spin text-primary" />}
          </div>
          {filesLoading && projectFiles.length === 0 ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="w-6 h-6 animate-spin text-primary" />
            </div>
          ) : projectFiles.length === 0 ? (
            <p className="text-sm text-muted-foreground text-center py-6">
              No indexed files found. Upload files to populate the knowledge base.
            </p>
          ) : (
            <div className="overflow-auto max-h-[500px] scrollbar-thin">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-card z-10">
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="pb-2 font-medium">File</th>
                    <th className="pb-2 font-medium w-36">Category</th>
                    <th className="pb-2 font-medium w-28">Type</th>
                    <th className="pb-2 font-medium w-20 text-right">Lines</th>
                    <th className="pb-2 font-medium w-16 text-right">Chunks</th>
                    <th className="pb-2 font-medium w-20 text-right">Size</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/50">
                  {projectFiles.map((file, idx) => {
                    const ext = file.file_path.split(".").pop()?.toLowerCase() || "";
                    const isCode = file.category === "Code";
                    const IconComponent = isCode ? FileCode : FileIcon;

                    // Category badge
                    const catClass = isCode
                      ? "bg-cyan-400/10 text-cyan-400 border-cyan-400/30"
                      : "bg-orange-400/10 text-orange-400 border-orange-400/30";
                    const catLabel = file.category || (isCode ? "Code" : "Supporting Document");

                    // Type label from language or extension
                    const LANG_LABELS: Record<string, string> = {
                      python: "Python", javascript: "JavaScript", typescript: "TypeScript",
                      csharp: "C#", java: "Java", sql: "SQL", tsql: "T-SQL", plsql: "PL/SQL",
                      html: "HTML", css: "CSS", go: "Go", rust: "Rust", php: "PHP",
                      ruby: "Ruby", c: "C", cpp: "C++", kotlin: "Kotlin", swift: "Swift",
                      cobol: "COBOL", vb: "VB.NET", xml: "XML", json: "JSON", yaml: "YAML",
                      markdown: "Markdown", powershell: "PowerShell", shell: "Shell",
                      abap: "ABAP", rpg: "RPG", scala: "Scala",
                    };
                    const lang = file.language?.toLowerCase() || "";
                    const typeLabel = LANG_LABELS[lang] || (ext ? `.${ext}` : lang || "—");

                    // Lines of code
                    const lines = file.line_count;
                    const linesDisplay = lines
                      ? lines >= 1000 ? `${(lines / 1000).toFixed(1)}K` : `${lines}`
                      : "—";

                    return (
                      <tr key={idx} className="hover:bg-muted/30 transition-colors">
                        <td className="py-2 pr-3">
                          <div className="flex items-center gap-2 min-w-0">
                            <IconComponent className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
                            <span className="truncate text-xs font-mono max-w-[240px]" title={file.file_path}>
                              {file.file_path}
                            </span>
                          </div>
                        </td>
                        <td className="py-2 pr-3">
                          <Badge variant="outline" className={`text-[10px] px-1.5 py-0 ${catClass}`}>
                            {catLabel}
                          </Badge>
                        </td>
                        <td className="py-2 pr-3">
                          <span className="text-xs text-muted-foreground">{typeLabel}</span>
                        </td>
                        <td className="py-2 text-right text-xs text-muted-foreground">{linesDisplay}</td>
                        <td className="py-2 text-right text-xs text-muted-foreground">{file.chunk_count ?? "—"}</td>
                        <td className="py-2 text-right text-xs text-muted-foreground">
                          {file.size_bytes
                            ? file.size_bytes < 1024
                              ? `${file.size_bytes} B`
                              : file.size_bytes < 1024 * 1024
                              ? `${(file.size_bytes / 1024).toFixed(1)} KB`
                              : `${(file.size_bytes / (1024 * 1024)).toFixed(1)} MB`
                            : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
};
