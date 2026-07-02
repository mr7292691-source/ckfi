import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Upload, Github, FolderGit2, GitBranch, X, FileCode, File as FileIcon } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";

interface SourceInputsStepProps {
  data: any;
  updateData: (data: any) => void;
}

// Supported file extensions across all tech stacks
const CODE_FILE_EXTENSIONS = [
  // Web / JavaScript / TypeScript
  ".js",".jsx",".ts",".tsx",".vue",".svelte",".mjs",".cjs",
  // Python
  ".py",
  // Java / JVM
  ".java",".kt",".scala",".groovy",".gradle",".jsp",
  // .NET / C# / VB.NET / ASP.NET
  ".cs",".vb",".aspx",".ascx",".cshtml",".razor",".csproj",".vbproj",".sln",".resx",".edmx",
  // C / C++ / Systems
  ".c",".h",".cpp",".hpp",".cc",".rs",".go",".swift",".m",".mm",
  // Ruby / PHP / Perl
  ".rb",".php",".pl",".pm",".perl",
  // Web
  ".html",".htm",".css",".scss",".sass",".less",
  // Database / SQL
  ".sql",".ddl",".dml",".prc",".fnc",".trg",".vw",".pkb",".pks",".pls",
  // Legacy / Mainframe
  ".cob",".cbl",".cpy",".cobol",  // COBOL
  ".tal",".tacl",".macro",        // HP Tandem
  ".rpg",".rpgle",".sqlrpgle",".rpgiv",".clle",".clp",  // IBM RPG / CL
  ".jcl",".proc",                 // IBM JCL
  ".pli",".pl1",                  // PL/I
  // SAP ABAP
  ".abap",".prog",
  // PowerBuilder
  ".pbl",".sru",".srw",
  // Delphi / Pascal
  ".pas",".dpr",".dfm",
  // VBA / VBScript
  ".bas",".cls",".frm",".vbs",
  // Shell / Scripts
  ".sh",".bash",".zsh",".ps1",".psm1",".bat",".cmd",
  // Web Services / Schemas
  ".wsdl",".xsd",".xsl",".xslt",".wadl",".raml",
  // Config / Data
  ".json",".yaml",".yml",".xml",".toml",".ini",".conf",".env",".properties",".config",
  // Build / DevOps
  ".dockerfile",".makefile",".mk",".pom",".tf",".tfvars",".bicep",
  // Supporting Documents & Presentations
  ".pdf",".docx",".doc",".pptx",".ppt",".rtf",".txt",".log",".transcript",
  // Demo Videos / Recordings
  ".mp4",".mov",".webm",".avi",".m4v",".mkv",
  // Documentation
  ".md",".rst",".adoc",
].join(",");

const getFileIcon = (filename: string) => {
  const ext = filename.split('.').pop()?.toLowerCase() || '';
  const codeExts = ['py','js','ts','tsx','jsx','java','cs','vb','cpp','c','go','rb','php','swift','kt','rs','scala','groovy','abap','rpg','rpgle','pli','pl1','jcl'];
  return codeExts.includes(ext) ? FileCode : FileIcon;
};

const FILE_BADGES: Record<string, { label: string; className: string }> = {
  cob:       { label: 'COBOL',        className: 'border-yellow-400/40 text-yellow-400' },
  cbl:       { label: 'COBOL',        className: 'border-yellow-400/40 text-yellow-400' },
  cpy:       { label: 'COBOL Copy',   className: 'border-yellow-400/40 text-yellow-400' },
  cobol:     { label: 'COBOL',        className: 'border-yellow-400/40 text-yellow-400' },
  tal:       { label: 'HP Tandem TAL',className: 'border-orange-400/40 text-orange-400' },
  tacl:      { label: 'HP Tandem TACL',className: 'border-orange-400/40 text-orange-400' },
  rpg:       { label: 'IBM RPG',      className: 'border-blue-400/40 text-blue-400' },
  rpgle:     { label: 'IBM RPGLE',    className: 'border-blue-400/40 text-blue-400' },
  sqlrpgle:  { label: 'SQL RPGLE',    className: 'border-blue-400/40 text-blue-400' },
  jcl:       { label: 'IBM JCL',      className: 'border-indigo-400/40 text-indigo-400' },
  pli:       { label: 'PL/I',         className: 'border-purple-400/40 text-purple-400' },
  pl1:       { label: 'PL/I',         className: 'border-purple-400/40 text-purple-400' },
  abap:      { label: 'SAP ABAP',     className: 'border-emerald-400/40 text-emerald-400' },
  pdf:       { label: 'PDF Doc',      className: 'border-red-400/40 text-red-400' },
  docx:      { label: 'Word Doc',     className: 'border-blue-500/40 text-blue-400' },
  doc:       { label: 'Word Doc',     className: 'border-blue-500/40 text-blue-400' },
  pptx:      { label: 'PowerPoint',   className: 'border-orange-500/40 text-orange-400' },
  wsdl:      { label: 'WSDL',         className: 'border-cyan-400/40 text-cyan-400' },
  xsd:       { label: 'XSD Schema',   className: 'border-cyan-400/40 text-cyan-400' },
  transcript:{ label: 'Transcript',   className: 'border-green-400/40 text-green-400' },
  mp4:       { label: 'Video',        className: 'border-purple-400/40 text-purple-400' },
  mov:       { label: 'Video',        className: 'border-purple-400/40 text-purple-400' },
  webm:      { label: 'Video',        className: 'border-purple-400/40 text-purple-400' },
  avi:       { label: 'Video',        className: 'border-purple-400/40 text-purple-400' },
  m4v:       { label: 'Video',        className: 'border-purple-400/40 text-purple-400' },
  mkv:       { label: 'Video',        className: 'border-purple-400/40 text-purple-400' },
};

const formatFileSize = (bytes: number) => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

export const SourceInputsStep = ({ data, updateData }: SourceInputsStepProps) => {
  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      const newFiles = Array.from(e.target.files);
      const existingFiles = data.files || [];
      // Merge new files, avoiding duplicates by name
      const existingNames = new Set(existingFiles.map((f: File) => f.name));
      const uniqueNewFiles = newFiles.filter(f => !existingNames.has(f.name));
      updateData({ files: [...existingFiles, ...uniqueNewFiles] });
    }
    // Reset input to allow selecting same file again
    e.target.value = '';
  };

  const removeFile = (index: number) => {
    const newFiles = [...(data.files || [])];
    newFiles.splice(index, 1);
    updateData({ files: newFiles });
  };

  const clearAllFiles = () => {
    updateData({ files: [] });
  };

  return (
    <div className="space-y-6">
      <div>
        <Label className="text-base font-semibold">Source Input Method</Label>
        <RadioGroup
          value={data.sourceType || "zip"}
          onValueChange={(value) => updateData({ sourceType: value })}
          className="mt-4 space-y-3"
        >
          <div className="flex items-center space-x-3 p-4 rounded-lg border hover:border-primary transition-smooth cursor-pointer">
            <RadioGroupItem value="zip" id="zip" />
            <Label htmlFor="zip" className="flex items-center gap-3 cursor-pointer flex-1">
              <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center">
                <Upload className="w-5 h-5 text-primary" />
              </div>
              <div>
                <p className="font-medium">Upload ZIP Archive</p>
                <p className="text-sm text-muted-foreground">
                  Upload a compressed repository snapshot
                </p>
              </div>
            </Label>
          </div>

          <div className="flex items-center space-x-3 p-4 rounded-lg border hover:border-primary transition-smooth cursor-pointer">
            <RadioGroupItem value="files" id="files" />
            <Label htmlFor="files" className="flex items-center gap-3 cursor-pointer flex-1">
              <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center">
                <FolderGit2 className="w-5 h-5 text-primary" />
              </div>
              <div>
                <p className="font-medium">Upload Individual Files</p>
                <p className="text-sm text-muted-foreground">
                  Select specific code files and scripts
                </p>
              </div>
            </Label>
          </div>

          <div className="flex items-center space-x-3 p-4 rounded-lg border hover:border-primary transition-smooth cursor-pointer">
            <RadioGroupItem value="scm" id="scm" />
            <Label htmlFor="scm" className="flex items-center gap-3 cursor-pointer flex-1">
              <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center">
                <Github className="w-5 h-5 text-primary" />
              </div>
              <div>
                <p className="font-medium">Connect to SCM</p>
                <p className="text-sm text-muted-foreground">
                  GitHub, Azure Repos, or Bitbucket
                </p>
              </div>
            </Label>
          </div>
        </RadioGroup>
      </div>

      {data.sourceType === "zip" && (
        <div className="p-6 border-2 border-dashed rounded-lg hover:border-primary transition-smooth">
          <Input
            type="file"
            accept=".zip"
            onChange={handleFileUpload}
            className="cursor-pointer"
          />
          <p className="text-sm text-muted-foreground mt-2">
            Upload a ZIP file containing your source code
          </p>
          {data.files && data.files.length > 0 && (
            <div className="mt-3 p-3 bg-muted rounded-lg">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium">{data.files[0].name}</span>
                <Button variant="ghost" size="sm" onClick={() => updateData({ files: [] })}>
                  <X className="h-4 w-4" />
                </Button>
              </div>
              <span className="text-xs text-muted-foreground">{formatFileSize(data.files[0].size)}</span>
            </div>
          )}
        </div>
      )}

      {data.sourceType === "files" && (
        <div className="space-y-4">
          <div className="p-6 border-2 border-dashed rounded-lg hover:border-primary transition-smooth">
            <Input
              type="file"
              multiple
              accept={CODE_FILE_EXTENSIONS}
              onChange={handleFileUpload}
              className="cursor-pointer"
            />
            <p className="text-sm text-muted-foreground mt-2">
              Source code (.py, .java, .cs, .vb, .sql, .rpg, .cob, .abap, .tal…),
              Documents (.pdf, .docx, .pptx, .txt), Schemas (.wsdl, .xsd),
              Demo Videos (.mp4, .mov, .webm)
            </p>
          </div>
          
          {data.files && data.files.length > 0 && (
            <div className="border rounded-lg">
              <div className="flex items-center justify-between p-3 border-b bg-muted/50">
                <span className="text-sm font-medium">
                  {data.files.length} file(s) selected
                </span>
                <Button variant="ghost" size="sm" onClick={clearAllFiles} className="text-destructive hover:text-destructive">
                  Clear All
                </Button>
              </div>
              <ScrollArea className="max-h-[200px]">
                <div className="p-2 space-y-1">
                  {data.files.map((file: File, idx: number) => {
                    const IconComponent = getFileIcon(file.name);
                    const ext = file.name.split('.').pop()?.toLowerCase() || '';
                    const badge = FILE_BADGES[ext];
                    return (
                      <div
                        key={idx}
                        className="flex items-center justify-between p-2 rounded hover:bg-muted/50 group"
                      >
                        <div className="flex items-center gap-2 min-w-0 flex-1">
                          <IconComponent className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                          <span className="text-sm truncate">{file.name}</span>
                          {badge && (
                            <Badge variant="outline" className={`text-xs flex-shrink-0 ${badge.className}`}>
                              {badge.label}
                            </Badge>
                          )}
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
      )}

      {data.sourceType === "scm" && (
        <div className="space-y-4">
          <div>
            <Label htmlFor="scm-provider">SCM Provider</Label>
            <Select
              value={data.scmProvider || ""}
              onValueChange={(value) => updateData({ scmProvider: value })}
            >
              <SelectTrigger className="mt-2">
                <SelectValue placeholder="Select provider" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="github">
                  <div className="flex items-center gap-2">
                    <Github className="w-4 h-4" />
                    GitHub
                  </div>
                </SelectItem>
                <SelectItem value="azure">
                  <div className="flex items-center gap-2">
                    <GitBranch className="w-4 h-4" />
                    Azure Repos
                  </div>
                </SelectItem>
                <SelectItem value="bitbucket">
                  <div className="flex items-center gap-2">
                    <FolderGit2 className="w-4 h-4" />
                    Bitbucket
                  </div>
                </SelectItem>
              </SelectContent>
            </Select>
          </div>

          {data.scmProvider && (
            <>
              <div>
                <Label htmlFor="repo-url">Repository URL</Label>
                <Input
                  id="repo-url"
                  placeholder="https://github.com/org/repo"
                  value={data.scmRepo || ""}
                  onChange={(e) => updateData({ scmRepo: e.target.value })}
                  className="mt-2"
                />
              </div>
              <Button variant="outline" className="w-full">
                <Github className="w-4 h-4 mr-2" />
                Connect to {data.scmProvider}
              </Button>
            </>
          )}
        </div>
      )}
    </div>
  );
};
