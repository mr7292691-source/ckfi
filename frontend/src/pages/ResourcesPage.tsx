import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import {
  ArrowLeft,
  Upload,
  Trash2,
  Play,
  FileText,
  Film,
  Download,
  Copy,
  Folder,
  Loader2,
  ExternalLink,
  X,
} from "lucide-react";

const API_BASE = import.meta.env.VITE_API_URL || "/api";
// Media files are served at /media/* (proxied to backend in dev, same origin in prod)
const MEDIA_BASE = "";

interface MediaItem {
  filename: string;
  original_name: string;
  media_type: "video" | "presentation" | "document";
  mime_type: string;
  size_bytes: number;
  url: string;
  uploaded_at: string;
  description?: string;
}

const formatSize = (bytes: number) => {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

const typeColors: Record<string, string> = {
  video: "border-purple-400/40 text-purple-400 bg-purple-400/10",
  presentation: "border-orange-400/40 text-orange-400 bg-orange-400/10",
  document: "border-blue-400/40 text-blue-400 bg-blue-400/10",
};

const typeIcons: Record<string, React.ReactNode> = {
  video: <Film className="w-5 h-5" />,
  presentation: <FileText className="w-5 h-5" />,
  document: <FileText className="w-5 h-5" />,
};

export default function ResourcesPage() {
  const navigate = useNavigate();
  const { toast } = useToast();

  const [items, setItems] = useState<MediaItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [description, setDescription] = useState("");
  const [playingItem, setPlayingItem] = useState<MediaItem | null>(null);
  const [deletingFilename, setDeletingFilename] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadMedia();
  }, []);

  const loadMedia = async () => {
    try {
      const res = await fetch(`${API_BASE}/media`);
      if (!res.ok) throw new Error("Failed to load media");
      const data: MediaItem[] = await res.json();
      setItems(data);
    } catch {
      toast({ title: "Error", description: "Could not load media files.", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", selectedFile);
      if (description.trim()) form.append("description", description.trim());

      const res = await fetch(`${API_BASE}/media/upload`, { method: "POST", body: form });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Upload failed");
      }
      const newItem: MediaItem = await res.json();
      setItems((prev) => [newItem, ...prev]);
      setSelectedFile(null);
      setDescription("");
      if (fileInputRef.current) fileInputRef.current.value = "";
      toast({ title: "Uploaded", description: `${newItem.original_name} is now available.` });
    } catch (e: any) {
      toast({ title: "Upload failed", description: e.message, variant: "destructive" });
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (item: MediaItem) => {
    setDeletingFilename(item.filename);
    try {
      const res = await fetch(`${API_BASE}/media/${item.filename}`, { method: "DELETE" });
      if (!res.ok) throw new Error("Delete failed");
      setItems((prev) => prev.filter((i) => i.filename !== item.filename));
      if (playingItem?.filename === item.filename) setPlayingItem(null);
      toast({ title: "Deleted", description: `${item.original_name} removed.` });
    } catch {
      toast({ title: "Error", description: "Could not delete file.", variant: "destructive" });
    } finally {
      setDeletingFilename(null);
    }
  };

  const copyLink = (item: MediaItem) => {
    const fullUrl = `${window.location.origin}${MEDIA_BASE}${item.url}`;
    navigator.clipboard.writeText(fullUrl);
    toast({ title: "Link copied", description: "Direct URL copied to clipboard." });
  };

  const videos = items.filter((i) => i.media_type === "video");
  const others = items.filter((i) => i.media_type !== "video");

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="border-b border-border bg-card/80 backdrop-blur-sm shadow-medium sticky top-0 z-50">
        <div className="container mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg gradient-primary flex items-center justify-center shadow-soft">
              <Folder className="w-5 h-5 text-primary-foreground" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-gradient-primary">Core Knowledge Fabric Engine</h1>
              <p className="text-xs text-muted-foreground">Resources &amp; Media Library</p>
            </div>
          </div>
          <Button variant="ghost" onClick={() => navigate("/")}>
            <ArrowLeft className="w-4 h-4 mr-2" />
            Back to Dashboard
          </Button>
        </div>
      </header>

      <main className="container mx-auto px-6 py-8 max-w-6xl">
        <div className="mb-6">
          <h2 className="text-2xl font-bold mb-1">Demo Videos &amp; Presentations</h2>
          <p className="text-muted-foreground text-sm">
            Upload video walkthroughs and slide decks. Anyone accessing this application can view and download them.
          </p>
        </div>

        {/* Upload Card */}
        <Card className="p-6 mb-8 border-primary/20">
          <h3 className="font-semibold mb-4 flex items-center gap-2">
            <Upload className="w-4 h-4 text-primary" />
            Upload New Resource
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
            <div className="md:col-span-2 space-y-3">
              <div>
                <Label className="text-sm mb-1 block">File</Label>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".mp4,.mov,.avi,.webm,.mkv,.m4v,.pptx,.ppt,.pdf,.docx,.doc"
                  className="block w-full text-sm text-muted-foreground file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-medium file:bg-primary/10 file:text-primary hover:file:bg-primary/20 cursor-pointer"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                />
                <p className="text-xs text-muted-foreground mt-1">
                  Videos: .mp4 .mov .webm .avi &nbsp;|&nbsp; Presentations: .pptx .ppt &nbsp;|&nbsp; Documents: .pdf .docx
                </p>
              </div>
              <div>
                <Label className="text-sm mb-1 block">Description (optional)</Label>
                <Input
                  placeholder="e.g. Q1 2026 Product Demo Walkthrough"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </div>
            </div>
            <Button
              onClick={handleUpload}
              disabled={!selectedFile || uploading}
              className="gradient-primary text-primary-foreground hover:opacity-90 h-10"
            >
              {uploading ? (
                <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Uploading…</>
              ) : (
                <><Upload className="w-4 h-4 mr-2" />Upload</>
              )}
            </Button>
          </div>
        </Card>

        {/* Video Player Modal */}
        {playingItem && (
          <div
            className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4"
            onClick={() => setPlayingItem(null)}
          >
            <div
              className="relative w-full max-w-4xl"
              onClick={(e) => e.stopPropagation()}
            >
              <Button
                variant="ghost"
                size="icon"
                className="absolute -top-10 right-0 text-white hover:text-white/70"
                onClick={() => setPlayingItem(null)}
              >
                <X className="w-5 h-5" />
              </Button>
              <p className="text-white text-sm mb-2 font-medium">{playingItem.original_name}</p>
              <video
                className="w-full rounded-lg shadow-2xl"
                controls
                autoPlay
                src={`${MEDIA_BASE}${playingItem.url}`}
              />
            </div>
          </div>
        )}

        {loading ? (
          <div className="flex items-center justify-center py-20 text-muted-foreground">
            <Loader2 className="w-6 h-6 mr-2 animate-spin" />
            Loading resources…
          </div>
        ) : items.length === 0 ? (
          <div className="text-center py-20 text-muted-foreground">
            <Film className="w-12 h-12 mx-auto mb-3 opacity-30" />
            <p className="text-lg font-medium">No resources uploaded yet</p>
            <p className="text-sm">Upload a video demo or presentation above to get started.</p>
          </div>
        ) : (
          <div className="space-y-8">
            {/* Videos section */}
            {videos.length > 0 && (
              <section>
                <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                  <Film className="w-5 h-5 text-purple-400" />
                  Video Demos
                  <Badge variant="secondary" className="ml-1">{videos.length}</Badge>
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {videos.map((item) => (
                    <Card key={item.filename} className="overflow-hidden group hover:border-purple-400/40 transition-colors">
                      {/* Thumbnail / Preview */}
                      <div className="relative bg-black aspect-video flex items-center justify-center">
                        <video
                          className="w-full h-full object-contain opacity-60"
                          src={`${MEDIA_BASE}${item.url}`}
                          muted
                          preload="metadata"
                        />
                        <button
                          className="absolute inset-0 flex items-center justify-center"
                          onClick={() => setPlayingItem(item)}
                        >
                          <div className="w-14 h-14 rounded-full bg-white/20 backdrop-blur-sm flex items-center justify-center hover:bg-white/30 transition-colors">
                            <Play className="w-6 h-6 text-white ml-1" />
                          </div>
                        </button>
                      </div>
                      <div className="p-4">
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0 flex-1">
                            <p className="font-medium text-sm truncate" title={item.original_name}>
                              {item.original_name}
                            </p>
                            {item.description && (
                              <p className="text-xs text-muted-foreground mt-0.5 line-clamp-2">{item.description}</p>
                            )}
                            <p className="text-xs text-muted-foreground mt-1">
                              {formatSize(item.size_bytes)} &middot; {formatDate(item.uploaded_at)}
                            </p>
                          </div>
                          <Badge className={`text-xs shrink-0 ${typeColors.video}`}>Video</Badge>
                        </div>
                        <div className="flex gap-2 mt-3">
                          <Button
                            size="sm"
                            variant="secondary"
                            className="flex-1"
                            onClick={() => setPlayingItem(item)}
                          >
                            <Play className="w-3 h-3 mr-1" />Play
                          </Button>
                          <Button size="sm" variant="ghost" onClick={() => copyLink(item)} title="Copy link">
                            <Copy className="w-3 h-3" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            asChild
                          >
                            <a href={`${MEDIA_BASE}${item.url}`} download={item.original_name} title="Download">
                              <Download className="w-3 h-3" />
                            </a>
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            className="text-destructive hover:text-destructive"
                            onClick={() => handleDelete(item)}
                            disabled={deletingFilename === item.filename}
                          >
                            {deletingFilename === item.filename
                              ? <Loader2 className="w-3 h-3 animate-spin" />
                              : <Trash2 className="w-3 h-3" />}
                          </Button>
                        </div>
                      </div>
                    </Card>
                  ))}
                </div>
              </section>
            )}

            {/* Presentations & Documents */}
            {others.length > 0 && (
              <section>
                <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                  <FileText className="w-5 h-5 text-orange-400" />
                  Presentations &amp; Documents
                  <Badge variant="secondary" className="ml-1">{others.length}</Badge>
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {others.map((item) => (
                    <Card key={item.filename} className="p-4 hover:border-orange-400/30 transition-colors">
                      <div className="flex items-start gap-3">
                        <div className={`w-10 h-10 rounded-lg flex items-center justify-center shrink-0 ${typeColors[item.media_type]}`}>
                          {typeIcons[item.media_type]}
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="font-medium text-sm truncate" title={item.original_name}>
                            {item.original_name}
                          </p>
                          {item.description && (
                            <p className="text-xs text-muted-foreground mt-0.5 line-clamp-2">{item.description}</p>
                          )}
                          <p className="text-xs text-muted-foreground mt-1">
                            {formatSize(item.size_bytes)} &middot; {formatDate(item.uploaded_at)}
                          </p>
                        </div>
                        <Badge className={`text-xs shrink-0 capitalize ${typeColors[item.media_type]}`}>
                          {item.media_type}
                        </Badge>
                      </div>
                      <div className="flex gap-2 mt-3 pt-3 border-t border-border/50">
                        <Button
                          size="sm"
                          variant="secondary"
                          className="flex-1"
                          asChild
                        >
                          <a
                            href={`${MEDIA_BASE}${item.url}`}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            <ExternalLink className="w-3 h-3 mr-1" />View
                          </a>
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => copyLink(item)} title="Copy link">
                          <Copy className="w-3 h-3" />
                        </Button>
                        <Button size="sm" variant="ghost" asChild>
                          <a href={`${MEDIA_BASE}${item.url}`} download={item.original_name} title="Download">
                            <Download className="w-3 h-3" />
                          </a>
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-destructive hover:text-destructive"
                          onClick={() => handleDelete(item)}
                          disabled={deletingFilename === item.filename}
                        >
                          {deletingFilename === item.filename
                            ? <Loader2 className="w-3 h-3 animate-spin" />
                            : <Trash2 className="w-3 h-3" />}
                        </Button>
                      </div>
                    </Card>
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
