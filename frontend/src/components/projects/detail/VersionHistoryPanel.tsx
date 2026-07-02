/**
 * VersionHistoryPanel — shows all quality-loop runs for an artifact,
 * lets the user view diffs and roll back to any prior version.
 */
import { useState, useEffect } from 'react';
import { api, ArtifactVersion } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '@/components/ui/sheet';
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip';
import {
  History,
  Trophy,
  ChevronRight,
  RotateCcw,
  GitCompare,
  Loader2,
  CheckCircle2,
  X,
} from 'lucide-react';

interface Props {
  analysisId: string;
  analysisType: string;
  onRollback?: () => void;
}

const STRATEGY_LABELS: Record<string, string> = {
  baseline: 'Baseline',
  standard: 'Standard',
  conservative: 'Conservative',
  chain_of_thought: 'Chain-of-Thought',
  synthesis: 'Synthesis',
};

const scoreColor = (s: number) =>
  s >= 80 ? 'text-emerald-400' : s >= 60 ? 'text-amber-400' : 'text-red-400';

const scoreBg = (s: number) =>
  s >= 80 ? 'bg-emerald-500/10 border-emerald-500/30' : s >= 60 ? 'bg-amber-500/10 border-amber-500/30' : 'bg-red-500/10 border-red-500/30';

export function VersionHistoryPanel({ analysisId, analysisType, onRollback }: Props) {
  const [open, setOpen] = useState(false);
  const [versions, setVersions] = useState<ArtifactVersion[]>([]);
  const [loading, setLoading] = useState(false);
  const [diffLoading, setDiffLoading] = useState(false);
  const [selectedV, setSelectedV] = useState<number | null>(null);
  const [compareV, setCompareV] = useState<number | null>(null);
  const [diff, setDiff] = useState<string>('');
  const [rollbackPending, setRollbackPending] = useState<number | null>(null);
  const [rolledBack, setRolledBack] = useState<number | null>(null);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    api.getVersions(analysisId)
      .then(setVersions)
      .catch(() => setVersions([]))
      .finally(() => setLoading(false));
  }, [open, analysisId]);

  const loadDiff = async (v1: number, v2: number) => {
    setDiffLoading(true);
    setDiff('');
    try {
      const res = await api.getDiff(analysisId, v1, v2);
      setDiff(res.diff);
    } catch {
      setDiff('Could not load diff.');
    } finally {
      setDiffLoading(false);
    }
  };

  const handleRollback = async (versionNum: number) => {
    setRollbackPending(versionNum);
    try {
      await api.rollback(analysisId, versionNum);
      setRolledBack(versionNum);
      onRollback?.();
    } catch {
      /* swallow */
    } finally {
      setRollbackPending(null);
    }
  };

  const handleSelectVersion = (num: number) => {
    if (selectedV === null) {
      setSelectedV(num);
      setDiff('');
    } else if (selectedV === num) {
      setSelectedV(null);
      setCompareV(null);
      setDiff('');
    } else {
      setCompareV(num);
      loadDiff(Math.min(selectedV, num), Math.max(selectedV, num));
    }
  };

  const clearSelection = () => {
    setSelectedV(null);
    setCompareV(null);
    setDiff('');
  };

  const bestVersion = versions.find(v => v.is_best);

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="outline" size="sm" className="gap-1.5 border-slate-700 text-slate-300 hover:text-white hover:bg-slate-700">
          <History className="w-3.5 h-3.5" />
          History
          {versions.length > 0 && (
            <Badge variant="secondary" className="ml-1 h-4 px-1 text-[10px]">
              {versions.length}
            </Badge>
          )}
        </Button>
      </SheetTrigger>

      <SheetContent side="right" className="w-[520px] sm:w-[580px] bg-slate-900 border-slate-700 p-0 flex flex-col">
        <SheetHeader className="px-5 pt-5 pb-3 border-b border-slate-700">
          <SheetTitle className="flex items-center gap-2 text-white">
            <History className="w-4 h-4 text-cyan-400" />
            Version History — {analysisType.toUpperCase()}
          </SheetTitle>
          <p className="text-xs text-slate-400 mt-1">
            Select two versions to compare, or roll back to any prior run.
          </p>
        </SheetHeader>

        <ScrollArea className="flex-1 px-5 py-4">
          {loading && (
            <div className="flex items-center justify-center py-12 text-slate-400">
              <Loader2 className="w-5 h-5 animate-spin mr-2" />
              Loading versions…
            </div>
          )}

          {!loading && versions.length === 0 && (
            <div className="text-center py-12 text-slate-500 text-sm">
              No version history yet. Enable the Quality Loop to generate multiple runs.
            </div>
          )}

          {!loading && versions.length > 0 && (
            <div className="space-y-2">
              {/* Selection hint */}
              {(selectedV !== null || compareV !== null) && (
                <div className="flex items-center justify-between text-xs text-cyan-300 bg-cyan-500/10 border border-cyan-500/20 rounded-lg px-3 py-2 mb-3">
                  <span>
                    {compareV === null
                      ? `Run ${selectedV} selected — pick another to diff`
                      : `Comparing Run ${Math.min(selectedV!, compareV)} → Run ${Math.max(selectedV!, compareV)}`}
                  </span>
                  <button onClick={clearSelection} className="hover:text-white ml-2">
                    <X className="w-3 h-3" />
                  </button>
                </div>
              )}

              {versions.map(v => {
                const isSelected = v.version_num === selectedV || v.version_num === compareV;
                return (
                  <div
                    key={v.id}
                    onClick={() => handleSelectVersion(v.version_num)}
                    className={`relative rounded-xl border p-3 cursor-pointer transition-all ${
                      isSelected
                        ? 'border-cyan-500/60 bg-cyan-500/10'
                        : 'border-slate-700 bg-slate-800/50 hover:border-slate-600'
                    }`}
                  >
                    {/* Best badge */}
                    {v.is_best && (
                      <div className="absolute -top-2 -right-2">
                        <span className="flex items-center gap-1 bg-amber-500 text-black text-[10px] font-bold px-2 py-0.5 rounded-full">
                          <Trophy className="w-2.5 h-2.5" /> BEST
                        </span>
                      </div>
                    )}

                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-mono text-slate-500">#{v.version_num}</span>
                        <span className="text-sm font-medium text-white">
                          {STRATEGY_LABELS[v.strategy] ?? v.strategy}
                        </span>
                        <Badge variant="outline" className="text-[10px] px-1 py-0 border-slate-600 text-slate-400">
                          {v.model_used}
                        </Badge>
                      </div>

                      <div className="flex items-center gap-3">
                        <span className={`text-sm font-bold ${scoreColor(v.quality_score)}`}>
                          {Math.round(v.quality_score)}%
                        </span>

                        <TooltipProvider>
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <Button
                                size="sm"
                                variant="ghost"
                                className="h-6 w-6 p-0 text-slate-400 hover:text-amber-400"
                                onClick={e => { e.stopPropagation(); handleRollback(v.version_num); }}
                                disabled={rollbackPending !== null}
                              >
                                {rollbackPending === v.version_num ? (
                                  <Loader2 className="w-3 h-3 animate-spin" />
                                ) : rolledBack === v.version_num ? (
                                  <CheckCircle2 className="w-3 h-3 text-emerald-400" />
                                ) : (
                                  <RotateCcw className="w-3 h-3" />
                                )}
                              </Button>
                            </TooltipTrigger>
                            <TooltipContent>Roll back to this version</TooltipContent>
                          </Tooltip>
                        </TooltipProvider>
                      </div>
                    </div>

                    <div className="flex items-center gap-4 mt-1.5 text-[11px] text-slate-500">
                      <span>Judge: {Math.round(v.judge_score)}</span>
                      <span>Grounding: {Math.round(v.grounding_score * 100)}%</span>
                      <span>T={v.temperature}</span>
                      <span className="ml-auto">{new Date(v.created_at).toLocaleTimeString()}</span>
                    </div>

                    {/* Score bar */}
                    <div className="mt-2 h-1 bg-slate-700 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all ${
                          v.quality_score >= 80 ? 'bg-emerald-500' : v.quality_score >= 60 ? 'bg-amber-500' : 'bg-red-500'
                        }`}
                        style={{ width: `${v.quality_score}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Diff viewer */}
          {(diffLoading || diff) && (
            <div className="mt-4">
              <div className="flex items-center gap-2 text-xs font-medium text-slate-300 mb-2">
                <GitCompare className="w-3.5 h-3.5 text-cyan-400" />
                Diff view
              </div>
              {diffLoading ? (
                <div className="flex items-center gap-2 text-xs text-slate-400 py-4">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Computing diff…
                </div>
              ) : (
                <pre className="text-[11px] leading-relaxed font-mono bg-slate-950 border border-slate-700 rounded-lg p-3 overflow-x-auto max-h-64 whitespace-pre-wrap">
                  {diff.split('\n').map((line, i) => (
                    <span
                      key={i}
                      className={
                        line.startsWith('+') ? 'text-emerald-400 block' :
                        line.startsWith('-') ? 'text-red-400 block' :
                        line.startsWith('@@') ? 'text-cyan-400 block' :
                        'text-slate-400 block'
                      }
                    >
                      {line || ' '}
                    </span>
                  ))}
                </pre>
              )}
            </div>
          )}
        </ScrollArea>

        {bestVersion && (
          <div className={`mx-5 mb-5 p-3 rounded-xl border text-xs ${scoreBg(bestVersion.quality_score)}`}>
            <div className="flex items-center gap-2 text-slate-200 font-medium">
              <Trophy className="w-3.5 h-3.5 text-amber-400" />
              Best version: Run {bestVersion.version_num} — {STRATEGY_LABELS[bestVersion.strategy] ?? bestVersion.strategy}
              <span className={`ml-auto font-bold ${scoreColor(bestVersion.quality_score)}`}>
                {Math.round(bestVersion.quality_score)}%
              </span>
            </div>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
