/**
 * ArtifactViewer — renders artifact markdown with an inline annotation sidebar.
 * Users can select text to create comments; existing comments are shown
 * as numbered markers in the document margin.
 */
import { useState, useEffect, useRef, useCallback } from 'react';
import { api, ArtifactComment } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  MessageSquare,
  Send,
  CheckCircle2,
  Trash2,
  Loader2,
  ChevronRight,
  ChevronDown,
} from 'lucide-react';

interface Props {
  analysisId: string;
  projectId: string;
  content: string;          // raw markdown / plain text
  className?: string;
}

interface PendingAnnotation {
  start: number;
  end: number;
  text: string;
}

export function ArtifactViewer({ analysisId, projectId, content, className }: Props) {
  const [comments, setComments] = useState<ArtifactComment[]>([]);
  const [loadingComments, setLoadingComments] = useState(false);
  const [pending, setPending] = useState<PendingAnnotation | null>(null);
  const [newBody, setNewBody] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const contentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setLoadingComments(true);
    api.getComments(analysisId)
      .then(setComments)
      .catch(() => setComments([]))
      .finally(() => setLoadingComments(false));
  }, [analysisId]);

  const handleMouseUp = useCallback(() => {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !contentRef.current) return;
    const range = sel.getRangeAt(0);
    const container = contentRef.current;
    if (!container.contains(range.startContainer)) return;

    // Compute char offset within content text
    const preRange = document.createRange();
    preRange.setStart(container, 0);
    preRange.setEnd(range.startContainer, range.startOffset);
    const start = preRange.toString().length;
    const end = start + range.toString().length;
    const text = range.toString().trim();
    if (text.length < 3) return;

    setPending({ start, end, text });
    setSidebarOpen(true);
    sel.removeAllRanges();
  }, []);

  const submitComment = async () => {
    if (!newBody.trim()) return;
    setSubmitting(true);
    try {
      const c = await api.addComment(analysisId, newBody.trim(), {
        author: 'SME',
        selection_start: pending?.start,
        selection_end: pending?.end,
        selection_text: pending?.text,
      });
      setComments(prev => [...prev, c]);
      setNewBody('');
      setPending(null);
    } finally {
      setSubmitting(false);
    }
  };

  const resolveComment = async (id: string) => {
    const updated = await api.updateComment(analysisId, id, { resolved: true });
    setComments(prev => prev.map(c => c.id === id ? updated : c));
  };

  const deleteComment = async (id: string) => {
    await api.deleteComment(analysisId, id);
    setComments(prev => prev.filter(c => c.id !== id));
  };

  const toggleExpanded = (id: string) =>
    setExpanded(prev => {
      const s = new Set(prev);
      s.has(id) ? s.delete(id) : s.add(id);
      return s;
    });

  const open = comments.filter(c => !c.resolved);
  const resolved = comments.filter(c => c.resolved);

  // Very simple markdown → html (headings, bold, code blocks, line breaks)
  const renderMarkdown = (text: string) => {
    return text
      .replace(/^### (.+)$/gm, '<h3 class="text-base font-semibold text-white mt-4 mb-1">$1</h3>')
      .replace(/^## (.+)$/gm, '<h2 class="text-lg font-bold text-white mt-6 mb-2 border-b border-slate-700 pb-1">$1</h2>')
      .replace(/^# (.+)$/gm, '<h1 class="text-xl font-bold text-cyan-300 mt-6 mb-2">$1</h1>')
      .replace(/\*\*(.+?)\*\*/g, '<strong class="text-slate-100">$1</strong>')
      .replace(/`([^`]+)`/g, '<code class="bg-slate-800 text-cyan-300 px-1 rounded text-xs">$1</code>')
      .replace(/^- (.+)$/gm, '<li class="ml-4 text-slate-300">• $1</li>')
      .replace(/^\d+\. (.+)$/gm, '<li class="ml-4 text-slate-300 list-decimal">$1</li>')
      .replace(/\n{2,}/g, '</p><p class="mb-3 text-slate-300 text-sm leading-relaxed">')
      .replace(/\n/g, '<br/>');
  };

  return (
    <div className={`flex gap-4 ${className ?? ''}`}>
      {/* Main content area */}
      <div className="flex-1 min-w-0 relative">
        {/* Comment button */}
        <div className="flex justify-end mb-2">
          <Button
            variant="outline"
            size="sm"
            className="gap-1.5 border-slate-700 text-slate-300 hover:text-white"
            onClick={() => setSidebarOpen(o => !o)}
          >
            <MessageSquare className="w-3.5 h-3.5" />
            Comments
            {open.length > 0 && (
              <Badge variant="secondary" className="ml-1 h-4 px-1 text-[10px] bg-amber-500/20 text-amber-300">
                {open.length}
              </Badge>
            )}
          </Button>
        </div>

        {/* Content */}
        <div
          ref={contentRef}
          onMouseUp={handleMouseUp}
          className="select-text prose prose-invert max-w-none bg-slate-900/50 border border-slate-700 rounded-xl p-5 text-sm leading-relaxed"
          dangerouslySetInnerHTML={{
            __html: `<p class="mb-3 text-slate-300 text-sm leading-relaxed">${renderMarkdown(content)}</p>`,
          }}
        />

        {/* Selection hint */}
        {!pending && (
          <p className="text-[11px] text-slate-600 mt-2 text-center">
            Select any text to add an annotation
          </p>
        )}

        {/* New comment form */}
        {pending && (
          <div className="mt-3 border border-cyan-500/30 bg-cyan-500/5 rounded-xl p-4">
            <p className="text-xs text-cyan-300 mb-2 font-medium">
              Annotating: <em className="text-slate-400">"{pending.text.slice(0, 60)}{pending.text.length > 60 ? '…' : ''}"</em>
            </p>
            <Textarea
              value={newBody}
              onChange={e => setNewBody(e.target.value)}
              placeholder="Add your comment or annotation…"
              className="bg-slate-800 border-slate-600 text-slate-200 text-sm min-h-[80px] resize-none"
              autoFocus
            />
            <div className="flex gap-2 mt-2">
              <Button
                size="sm"
                className="bg-cyan-600 hover:bg-cyan-500 text-white gap-1.5"
                onClick={submitComment}
                disabled={submitting || !newBody.trim()}
              >
                {submitting ? <Loader2 className="w-3 h-3 animate-spin" /> : <Send className="w-3 h-3" />}
                Add Comment
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="text-slate-400 hover:text-white"
                onClick={() => { setPending(null); setNewBody(''); }}
              >
                Cancel
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Sidebar */}
      {sidebarOpen && (
        <div className="w-72 flex-shrink-0">
          <div className="bg-slate-900 border border-slate-700 rounded-xl overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-slate-700">
              <span className="text-sm font-medium text-white">Annotations</span>
              <Button
                variant="ghost"
                size="sm"
                className="h-6 w-6 p-0 text-slate-400 hover:text-white"
                onClick={() => setSidebarOpen(false)}
              >
                ✕
              </Button>
            </div>

            <ScrollArea className="max-h-[600px]">
              {loadingComments && (
                <div className="flex items-center justify-center py-8 text-slate-400">
                  <Loader2 className="w-4 h-4 animate-spin mr-2" />
                  Loading…
                </div>
              )}

              {!loadingComments && comments.length === 0 && (
                <p className="text-xs text-slate-500 text-center py-8 px-4">
                  No annotations yet. Select text in the document to add one.
                </p>
              )}

              {/* Open comments */}
              {open.length > 0 && (
                <div className="p-3 space-y-2">
                  <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Open ({open.length})</p>
                  {open.map((c, idx) => (
                    <CommentCard
                      key={c.id}
                      comment={c}
                      index={idx + 1}
                      expanded={expanded.has(c.id)}
                      onToggle={() => toggleExpanded(c.id)}
                      onResolve={() => resolveComment(c.id)}
                      onDelete={() => deleteComment(c.id)}
                    />
                  ))}
                </div>
              )}

              {/* Resolved comments */}
              {resolved.length > 0 && (
                <div className="p-3 space-y-2 border-t border-slate-700">
                  <p className="text-[11px] font-medium text-slate-600 uppercase tracking-wider">Resolved ({resolved.length})</p>
                  {resolved.map((c, idx) => (
                    <CommentCard
                      key={c.id}
                      comment={c}
                      index={open.length + idx + 1}
                      expanded={expanded.has(c.id)}
                      onToggle={() => toggleExpanded(c.id)}
                      onDelete={() => deleteComment(c.id)}
                    />
                  ))}
                </div>
              )}
            </ScrollArea>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Comment card ──────────────────────────────────────────────────────────────

interface CardProps {
  comment: ArtifactComment;
  index: number;
  expanded: boolean;
  onToggle: () => void;
  onResolve?: () => void;
  onDelete: () => void;
}

function CommentCard({ comment, index, expanded, onToggle, onResolve, onDelete }: CardProps) {
  return (
    <div className={`rounded-lg border p-3 text-xs ${comment.resolved ? 'border-slate-700/50 bg-slate-800/30 opacity-60' : 'border-slate-700 bg-slate-800/60'}`}>
      <div className="flex items-center gap-2 mb-1.5">
        <span className="w-4 h-4 rounded-full bg-slate-600 text-white flex items-center justify-center text-[9px] font-bold flex-shrink-0">
          {index}
        </span>
        <span className="font-medium text-slate-300 flex-1">{comment.author}</span>
        <button onClick={onToggle} className="text-slate-500 hover:text-slate-300">
          {expanded ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
        </button>
      </div>

      {comment.selection_text && (
        <p className="text-slate-500 italic mb-1 text-[10px] truncate">
          "{comment.selection_text}"
        </p>
      )}

      <p className={`text-slate-300 leading-relaxed ${expanded ? '' : 'line-clamp-2'}`}>
        {comment.body}
      </p>

      <div className="flex items-center gap-1.5 mt-2">
        <span className="text-slate-600 text-[10px] flex-1">
          {new Date(comment.created_at).toLocaleDateString()}
        </span>
        {!comment.resolved && onResolve && (
          <button
            onClick={onResolve}
            className="text-emerald-500 hover:text-emerald-400 flex items-center gap-0.5"
            title="Mark resolved"
          >
            <CheckCircle2 className="w-3 h-3" />
          </button>
        )}
        <button
          onClick={onDelete}
          className="text-red-500/60 hover:text-red-400"
          title="Delete"
        >
          <Trash2 className="w-3 h-3" />
        </button>
      </div>
    </div>
  );
}
