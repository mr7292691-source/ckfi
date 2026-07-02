/**
 * OnboardingWizard — shown once on first visit (stored in localStorage).
 * 3-step overlay guiding the user through the platform.
 */
import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import {
  Upload,
  Cpu,
  FileText,
  ChevronRight,
  ChevronLeft,
  X,
  Sparkles,
  CheckCircle2,
  Search,
} from 'lucide-react';

const STORAGE_KEY = 'ckfe_onboarding_session';

const STEPS = [
  {
    icon: Sparkles,
    color: 'text-cyan-400',
    bg: 'bg-cyan-500/10 border-cyan-500/20',
    title: 'Welcome to Core Knowledge Fabric Engine',
    subtitle: 'AI-powered legacy modernisation — from code to enterprise-grade artifacts in minutes.',
    body: (
      <ul className="space-y-3 text-sm text-slate-300">
        {[
          'Upload source code, ZIP archives, or GitHub repositories',
          'A team of 5 AI agents analyses your codebase in parallel',
          'Generate BRDs, FRDs, TDDs, Migration Plans, Test Cases, and more',
          'Quality Loop runs up to 5 iterations targeting 90% accuracy',
          'SME feedback is incorporated into the next generation',
        ].map((item, i) => (
          <li key={i} className="flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
            {item}
          </li>
        ))}
      </ul>
    ),
  },
  {
    icon: Upload,
    color: 'text-violet-400',
    bg: 'bg-violet-500/10 border-violet-500/20',
    title: 'Step 1 — Upload Your Codebase',
    subtitle: 'Start by creating a project and uploading your legacy source code.',
    body: (
      <div className="space-y-4 text-sm text-slate-300">
        <div className="bg-slate-800 rounded-xl p-4 border border-slate-700">
          <p className="font-medium text-white mb-2">Supported sources</p>
          <div className="grid grid-cols-2 gap-2 text-xs text-slate-400">
            {['ZIP archives', 'Individual files', 'GitHub repositories', 'COBOL / TANDEM', 'RPG / ABAP / JCL', 'Word / PDF / PPTX'].map(s => (
              <div key={s} className="flex items-center gap-1.5">
                <div className="w-1.5 h-1.5 rounded-full bg-violet-400" />
                {s}
              </div>
            ))}
          </div>
        </div>
        <p className="text-slate-400">
          After upload, the platform indexes your code with hybrid BM25 + semantic search, making every function, class, and table queryable.
        </p>
      </div>
    ),
  },
  {
    icon: Cpu,
    color: 'text-amber-400',
    bg: 'bg-amber-500/10 border-amber-500/20',
    title: 'Step 2 — Generate Artifacts',
    subtitle: 'Choose a deliverable type and let the multi-agent pipeline do the work.',
    body: (
      <div className="space-y-4 text-sm text-slate-300">
        <div className="grid grid-cols-2 gap-2 text-xs">
          {[
            { label: 'BRD', desc: 'Business Requirements', color: 'border-cyan-500/30 text-cyan-300' },
            { label: 'FRD', desc: 'Functional Requirements', color: 'border-violet-500/30 text-violet-300' },
            { label: 'TDD', desc: 'Technical Design', color: 'border-blue-500/30 text-blue-300' },
            { label: 'Migration Plan', desc: 'Phase-by-phase roadmap', color: 'border-rose-500/30 text-rose-300' },
            { label: 'User Stories', desc: 'Agile backlog', color: 'border-amber-500/30 text-amber-300' },
            { label: 'Test Cases', desc: 'Functional & edge cases', color: 'border-orange-500/30 text-orange-300' },
          ].map(({ label, desc, color }) => (
            <div key={label} className={`border rounded-lg px-3 py-2 ${color}`}>
              <p className="font-medium">{label}</p>
              <p className="text-slate-500 text-[11px]">{desc}</p>
            </div>
          ))}
        </div>
        <p className="text-slate-400">
          Enable <strong className="text-white">Quality Loop</strong> to automatically run up to 5 passes and propose the best version. Add SME feedback between runs to steer the output.
        </p>
      </div>
    ),
  },
  {
    icon: Search,
    color: 'text-emerald-400',
    bg: 'bg-emerald-500/10 border-emerald-500/20',
    title: 'Step 3 — Chat, Search & Export',
    subtitle: 'Interact with your codebase and export polished documents.',
    body: (
      <div className="space-y-4 text-sm text-slate-300">
        <div className="space-y-3">
          {[
            { icon: '💬', title: 'Chat with your code', desc: 'Ask natural language questions — the AI answers from indexed source code' },
            { icon: '🔍', title: 'Global Search (⌘K)', desc: 'Search across all generated artifacts instantly' },
            { icon: '📥', title: 'Professional exports', desc: 'Download as Word (.docx), Markdown, or HTML — named BRD_ProjectName_v1.0.docx' },
            { icon: '🔄', title: 'Version history', desc: 'Compare runs side-by-side, annotate, and roll back to any version' },
          ].map(({ icon, title, desc }) => (
            <div key={title} className="flex items-start gap-3">
              <span className="text-lg flex-shrink-0">{icon}</span>
              <div>
                <p className="font-medium text-white text-xs">{title}</p>
                <p className="text-slate-400 text-xs">{desc}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    ),
  },
];

interface Props {
  onDone?: () => void;
}

export function OnboardingWizard({ onDone }: Props) {
  const [visible, setVisible] = useState(false);
  const [step, setStep] = useState(0);
  const navigate = useNavigate();

  useEffect(() => {
    const done = sessionStorage.getItem(STORAGE_KEY);
    if (!done) setVisible(true);
  }, []);

  const dismiss = () => {
    sessionStorage.setItem(STORAGE_KEY, '1');
    setVisible(false);
    onDone?.();
  };

  const finish = () => {
    dismiss();
    navigate('/projects/new');
  };

  if (!visible) return null;

  const current = STEPS[step];
  const Icon = current.icon;
  const isLast = step === STEPS.length - 1;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/70 backdrop-blur-md" onClick={dismiss} />

      {/* Card */}
      <div className="relative w-full max-w-lg bg-slate-900 border border-slate-700 rounded-2xl shadow-2xl overflow-hidden">
        {/* Close */}
        <button
          onClick={dismiss}
          className="absolute top-4 right-4 text-slate-500 hover:text-slate-300 z-10"
        >
          <X className="w-4 h-4" />
        </button>

        {/* Progress dots */}
        <div className="absolute top-4 left-1/2 -translate-x-1/2 flex gap-1.5">
          {STEPS.map((_, i) => (
            <div
              key={i}
              className={`h-1.5 rounded-full transition-all ${
                i === step ? 'w-6 bg-cyan-400' : i < step ? 'w-1.5 bg-slate-500' : 'w-1.5 bg-slate-700'
              }`}
            />
          ))}
        </div>

        {/* Header */}
        <div className={`px-8 pt-12 pb-6 border-b border-slate-700`}>
          <div className={`inline-flex items-center justify-center w-12 h-12 rounded-2xl border mb-4 ${current.bg}`}>
            <Icon className={`w-6 h-6 ${current.color}`} />
          </div>
          <h2 className="text-lg font-bold text-white mb-1">{current.title}</h2>
          <p className="text-sm text-slate-400">{current.subtitle}</p>
        </div>

        {/* Body */}
        <div className="px-8 py-6">{current.body}</div>

        {/* Footer */}
        <div className="px-8 pb-6 flex items-center justify-between">
          <Button
            variant="ghost"
            size="sm"
            className="text-slate-500 hover:text-slate-300 gap-1"
            onClick={() => setStep(s => Math.max(s - 1, 0))}
            disabled={step === 0}
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            Back
          </Button>

          <div className="flex gap-2">
            {!isLast && (
              <Button
                variant="ghost"
                size="sm"
                className="text-slate-500 hover:text-slate-300"
                onClick={dismiss}
              >
                Skip
              </Button>
            )}

            <Button
              size="sm"
              className="bg-cyan-600 hover:bg-cyan-500 text-white gap-1.5"
              onClick={finish}
            >
              <FileText className="w-3.5 h-3.5" />
              Create Project
            </Button>

            {!isLast && (
              <Button
                size="sm"
                className="bg-slate-700 hover:bg-slate-600 text-white gap-1"
                onClick={() => setStep(s => s + 1)}
              >
                Next
                <ChevronRight className="w-3.5 h-3.5" />
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
