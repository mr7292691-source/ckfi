/**
 * GlobalSearch — Cmd/Ctrl+K modal for searching across all artifacts.
 * Mount once at App level; it opens on keyboard shortcut or programmatically.
 */
import { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, SearchResult } from '@/lib/api';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Search, FileText, Loader2, X, ArrowRight } from 'lucide-react';

const TYPE_LABELS: Record<string, string> = {
  brd: 'BRD',
  frd: 'FRD',
  tdd: 'TDD',
  db_analysis: 'DB Analysis',
  user_stories: 'User Stories',
  test_cases: 'Test Cases',
  migration_plan: 'Migration Plan',
  reverse_eng: 'Reverse Eng',
};

const TYPE_COLORS: Record<string, string> = {
  brd: 'bg-cyan-500/20 text-cyan-300',
  frd: 'bg-violet-500/20 text-violet-300',
  tdd: 'bg-blue-500/20 text-blue-300',
  db_analysis: 'bg-green-500/20 text-green-300',
  user_stories: 'bg-amber-500/20 text-amber-300',
  test_cases: 'bg-orange-500/20 text-orange-300',
  migration_plan: 'bg-rose-500/20 text-rose-300',
  reverse_eng: 'bg-slate-500/20 text-slate-300',
};

export function GlobalSearch() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  // Keyboard shortcut: Cmd+K / Ctrl+K
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setOpen(prev => !prev);
      }
      if (e.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  // Focus input when opened
  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 50);
      setQuery('');
      setResults([]);
      setSelectedIdx(0);
    }
  }, [open]);

  // Debounced search
  useEffect(() => {
    if (!query.trim() || query.length < 2) {
      setResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await api.search(query.trim());
        setResults(res.slice(0, 12));
        setSelectedIdx(0);
      } catch {
        setResults([]);
      } finally {
        setLoading(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [query]);

  const goToResult = useCallback((r: SearchResult) => {
    navigate(`/projects/${r.project_id}`);
    setOpen(false);
  }, [navigate]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIdx(i => Math.min(i + 1, results.length - 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIdx(i => Math.max(i - 1, 0));
    } else if (e.key === 'Enter' && results[selectedIdx]) {
      goToResult(results[selectedIdx]);
    }
  };

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-24"
      onClick={() => setOpen(false)}
    >
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />

      {/* Modal */}
      <div
        className="relative w-full max-w-2xl mx-4 bg-slate-900 border border-slate-700 rounded-2xl shadow-2xl overflow-hidden"
        onClick={e => e.stopPropagation()}
      >
        {/* Search input */}
        <div className="flex items-center gap-3 px-4 py-3 border-b border-slate-700">
          <Search className="w-4 h-4 text-slate-400 flex-shrink-0" />
          <Input
            ref={inputRef}
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search across all artifacts…"
            className="flex-1 bg-transparent border-none text-white placeholder:text-slate-500 focus-visible:ring-0 text-sm h-auto p-0"
          />
          {loading && <Loader2 className="w-4 h-4 text-slate-400 animate-spin flex-shrink-0" />}
          <button
            onClick={() => setOpen(false)}
            className="text-slate-500 hover:text-slate-300 flex-shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Hints when empty */}
        {!query && (
          <div className="px-5 py-8 text-center">
            <FileText className="w-8 h-8 text-slate-600 mx-auto mb-3" />
            <p className="text-sm text-slate-400">Search across BRDs, FRDs, TDDs, and all generated artifacts</p>
            <p className="text-xs text-slate-600 mt-1">Type at least 2 characters to search</p>
          </div>
        )}

        {/* No results */}
        {query.length >= 2 && !loading && results.length === 0 && (
          <div className="px-5 py-8 text-center text-sm text-slate-500">
            No artifacts found for "{query}"
          </div>
        )}

        {/* Results list */}
        {results.length > 0 && (
          <ul className="divide-y divide-slate-800 max-h-96 overflow-y-auto">
            {results.map((r, idx) => (
              <li
                key={r.analysis_id}
                onClick={() => goToResult(r)}
                className={`flex items-start gap-3 px-4 py-3 cursor-pointer transition-colors ${
                  idx === selectedIdx ? 'bg-slate-800' : 'hover:bg-slate-800/50'
                }`}
              >
                <FileText className="w-4 h-4 text-slate-500 flex-shrink-0 mt-0.5" />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-sm font-medium text-white truncate">
                      {r.project_name}
                    </span>
                    <Badge className={`text-[10px] px-1.5 py-0 ${TYPE_COLORS[r.analysis_type] ?? 'bg-slate-600/20 text-slate-400'}`}>
                      {TYPE_LABELS[r.analysis_type] ?? r.analysis_type}
                    </Badge>
                    {r.quality_score > 0 && (
                      <span className={`text-[10px] font-mono ml-auto ${r.quality_score >= 80 ? 'text-emerald-400' : r.quality_score >= 60 ? 'text-amber-400' : 'text-red-400'}`}>
                        {Math.round(r.quality_score * 100)}%
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-400 truncate leading-relaxed">
                    {r.snippet}
                  </p>
                </div>
                <ArrowRight className="w-3 h-3 text-slate-600 flex-shrink-0 mt-1" />
              </li>
            ))}
          </ul>
        )}

        {/* Footer hint */}
        <div className="px-4 py-2 border-t border-slate-800 flex items-center gap-4 text-[11px] text-slate-600">
          <span><kbd className="bg-slate-800 px-1 rounded">↑↓</kbd> navigate</span>
          <span><kbd className="bg-slate-800 px-1 rounded">Enter</kbd> open project</span>
          <span><kbd className="bg-slate-800 px-1 rounded">Esc</kbd> close</span>
          <span className="ml-auto"><kbd className="bg-slate-800 px-1 rounded">⌘K</kbd> toggle</span>
        </div>
      </div>
    </div>
  );
}
