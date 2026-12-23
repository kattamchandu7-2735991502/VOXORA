import React, { createContext, useCallback, useContext, useState } from 'react';
import { AlertCircle, CheckCircle2, Inbox, Info, Languages, Moon, Sun, Type, X } from 'lucide-react';
import { useLang, UI_LANGUAGES, type UILang } from '../context/LangContext';

interface Toast {
  id: number;
  message: string;
  tone: 'success' | 'error' | 'info';
}

const ToastContext = createContext<{ push: (msg: string, tone?: Toast['tone']) => void } | null>(null);

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const push = useCallback((message: string, tone: Toast['tone'] = 'info') => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, tone }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 4000);
  }, []);
  return (
    <ToastContext.Provider value={{ push }}>
      {children}
      <div className="fixed top-16 right-5 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none px-4 sm:px-0">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-start gap-2.5 rounded-[8px] border px-4 py-3 text-[13px] bg-white shadow-sm ${
              t.tone === 'success'
                ? 'border-emerald-200 text-emerald-900'
                : t.tone === 'error'
                ? 'border-red-200 text-red-900'
                : 'border-slate-200 text-[#0B1F3A]'
            }`}
          >
            {t.tone === 'success' ? (
              <CheckCircle2 className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" strokeWidth={1.75} />
            ) : t.tone === 'error' ? (
              <AlertCircle className="w-4 h-4 text-[#DC2626] shrink-0 mt-0.5" strokeWidth={1.75} />
            ) : (
              <Info className="w-4 h-4 text-[#1D4ED8] shrink-0 mt-0.5" strokeWidth={1.75} />
            )}
            <span className="flex-1">{t.message}</span>
            <button
              aria-label="Dismiss notification"
              onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
              className="text-slate-400 hover:text-slate-700"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
};

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used within ToastProvider');
  return ctx;
}

const STATUS_STYLE: Record<string, string> = {
  RESOLVED: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  COMPLETED: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  NOT_REQUIRED: 'bg-slate-100 text-slate-600 border-slate-200',
  WAIVED: 'bg-slate-100 text-slate-700 border-slate-200',
  IN_PROGRESS: 'bg-blue-50 text-blue-800 border-blue-200',
  ASSIGNED: 'bg-blue-50 text-blue-700 border-blue-200',
  AI_ANALYZED: 'bg-slate-100 text-slate-700 border-slate-200',
  SUBMITTED: 'bg-slate-100 text-slate-700 border-slate-200',
  PENDING: 'bg-orange-50 text-orange-800 border-orange-200',
  NEEDS_INFO: 'bg-orange-50 text-orange-800 border-orange-200',
  REOPENED: 'bg-orange-50 text-orange-800 border-orange-200',
  BLOCKED_BY_DEPENDENCY: 'bg-slate-100 text-slate-600 border-slate-200',
  ESCALATED: 'bg-red-50 text-red-800 border-red-200',
  SPAM_FLAGGED: 'bg-red-50 text-red-800 border-red-200',
};

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => (
  <span
    className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[12px] font-medium border whitespace-nowrap ${
      STATUS_STYLE[status] || 'bg-slate-100 text-slate-700 border-slate-200'
    }`}
  >
    {status.replace(/_/g, ' ')}
  </span>
);

const PRIORITY_STYLE: Record<string, string> = {
  CRITICAL: 'bg-red-50 text-red-800 border-red-200',
  HIGH: 'bg-orange-50 text-orange-800 border-orange-200',
  MEDIUM: 'bg-blue-50 text-blue-800 border-blue-200',
  LOW: 'bg-slate-100 text-slate-700 border-slate-200',
};

export const PriorityBadge: React.FC<{ priority: string }> = ({ priority }) => (
  <span
    className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[12px] font-medium border whitespace-nowrap ${
      PRIORITY_STYLE[priority] || 'bg-slate-100 text-slate-700 border-slate-200'
    }`}
  >
    {priority}
  </span>
);

export const EmptyState: React.FC<{
  title: string;
  description?: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="flex flex-col items-center justify-center text-center py-12 px-4">
    <Inbox className="w-8 h-8 text-slate-400 mb-3" strokeWidth={1.5} />
    <p className="text-[15px] font-medium text-[#0B1F3A]">{title}</p>
    {description && <p className="text-[13px] text-slate-500 mt-1 max-w-sm">{description}</p>}
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const LoadingSkeleton: React.FC<{ rows?: number }> = ({ rows = 3 }) => (
  <div className="space-y-3 animate-pulse">
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-14 rounded-[10px] bg-slate-200/70" />
    ))}
  </div>
);

export const AccessibilityBar: React.FC = () => {
  const { lang, setLang } = useLang();
  const [large, setLarge] = useState(false);
  const [darkTheme, setDarkTheme] = useState<boolean>(() =>
    localStorage.getItem('voxora_bw_theme') === 'dark'
  );

  React.useEffect(() => {
    document.documentElement.classList.toggle('bw-dark', darkTheme);
  }, [darkTheme]);

  const toggleSize = () => {
    const next = !large;
    setLarge(next);
    document.documentElement.style.setProperty('--vxr-scale', next ? '1.12' : '1');
  };

  const toggleTheme = () => {
    const next = !darkTheme;
    setDarkTheme(next);
    localStorage.setItem('voxora_bw_theme', next ? 'dark' : 'light');
  };

  return (
    <div className="inline-flex items-center gap-1.5">
      <div className="relative inline-flex items-center">
        <Languages className="w-3.5 h-3.5 text-slate-500 absolute left-2 pointer-events-none" strokeWidth={1.75} />
        <select
          aria-label="Select website language"
          value={lang}
          onChange={(e) => setLang(e.target.value as UILang)}
          className="vxr-util-btn h-8 pl-7 pr-2 rounded-[6px] text-[12px] font-medium border border-[#E2E8F0] bg-white text-[#14083A] hover:border-[#8B5CFF] cursor-pointer"
        >
          {UI_LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>{l.label}</option>
          ))}
        </select>
      </div>
      <button
        type="button"
        onClick={toggleSize}
        title="Toggle larger text"
        className={`vxr-util-btn inline-flex items-center gap-1 px-2 h-8 rounded-[6px] text-[12px] font-medium border transition ${
          large ? 'bg-[#14083A] text-white border-[#14083A]' : 'border-[#E2E8F0] bg-white text-[#14083A] hover:border-[#14083A]'
        }`}
      >
        <Type className="w-3.5 h-3.5" strokeWidth={1.75} /> A+
      </button>
      <button
        type="button"
        onClick={toggleTheme}
        title={darkTheme ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
        aria-label={darkTheme ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
        className="vxr-util-btn inline-flex items-center gap-1.5 px-2.5 h-8 rounded-[6px] text-[12px] font-medium border border-[#E2E8F0] bg-white text-[#14083A] hover:border-[#14083A] transition"
      >
        {darkTheme ? <Sun className="w-3.5 h-3.5" strokeWidth={1.75} /> : <Moon className="w-3.5 h-3.5" strokeWidth={1.75} />}
        <span className="hidden sm:inline">{darkTheme ? 'Light' : 'Dark'}</span>
      </button>
    </div>
  );
};

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: '' };
  }
  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error.message || 'Unexpected error.' };
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] p-6">
          <div className="max-w-md w-full bg-white border border-[#E2E8F0] rounded-[12px] p-6 text-center">
            <AlertCircle className="w-8 h-8 text-[#DC2626] mx-auto mb-3" />
            <h1 className="text-[18px] font-semibold text-[#0B1F3A]">Something went wrong</h1>
            <p className="text-[14px] text-slate-600 mt-1">{this.state.message}</p>
            <button
              onClick={() => window.location.reload()}
              className="mt-4 px-4 py-2 bg-[#1D4ED8] text-white rounded-[8px] text-[14px] font-medium"
            >
              Reload Page
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function formatDateTime(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
}
