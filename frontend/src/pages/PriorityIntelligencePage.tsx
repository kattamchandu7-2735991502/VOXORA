import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiFetch } from '../api';
import { EmptyState, formatDate, formatDateTime, LoadingSkeleton, StatusBadge, useToast } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useRealtimeUpdates } from '../hooks/useRealtimeUpdates';
import type { Department } from '../types';

interface FactorItem {
  score: number;
  weight: number;
}

interface PriorityItem {
  id: number;
  queue_rank?: number;
  tracking_id: string;
  title: string;
  summary: string;
  category: string;
  primary_department_id: number;
  primary_department_name: string;
  state: string;
  district: string;
  ward: string;
  status: string;
  priority_level: 'P0' | 'P1' | 'P2' | 'P3';
  priority_label: string;
  priority_score: number;
  factors: Record<string, FactorItem>;
  explanation: string;
  recommended_action: string;
  estimated_people_affected: number;
  emergency_flag: boolean;
  needs_human_review: boolean;
  priority_overridden: boolean;
  is_multi_dept: boolean;
  subtask_depts: string[];
  sla_due_at?: string | null;
  priority_evaluated_at?: string | null;
  created_at: string;
  can_modify: boolean;
}

interface PriorityAnalytics {
  kpis: {
    total_analysed: number;
    P0: number;
    P1: number;
    P2: number;
    P3: number;
    awaiting_action: number;
    needs_human_review: number;
    emergencies: number;
  };
  distribution: { level: string; code: string; count: number }[];
  by_department: { department: string; P0: number; P1: number; P2: number; P3: number; total: number }[];
  by_location_critical: { location: string; critical_high: number }[];
}

interface HistoryEntry {
  id: number;
  old_level: string;
  new_level: string;
  old_score: number;
  new_score: number;
  change_type: string;
  reason: string;
  changed_by_name: string;
  created_at: string;
}

const LEVEL_STYLES: Record<string, { badge: string; bar: string; color: string; short: string }> = {
  P0: {
    badge: 'bg-red-50 text-[#B91C1C] border-red-200',
    bar: '#DC2626',
    color: '#B91C1C',
    short: 'Critical',
  },
  P1: {
    badge: 'bg-orange-50 text-[#B45309] border-orange-200',
    bar: '#EA580C',
    color: '#B45309',
    short: 'High',
  },
  P2: {
    badge: 'bg-blue-50 text-[#6D8196] border-blue-200',
    bar: '#6D8196',
    color: '#6D8196',
    short: 'Medium',
  },
  P3: {
    badge: 'bg-emerald-50 text-[#15803D] border-emerald-200',
    bar: '#15803D',
    color: '#15803D',
    short: 'Low',
  },
};

const FACTOR_LABELS: Record<string, string> = {
  severity: 'Problem Severity',
  public_safety: 'Public Safety Risk',
  people_affected: 'People Affected',
  health_env: 'Health & Environment',
  duration: 'Unresolved Duration / SLA',
  emergency: 'Emergency Conditions',
};

export const PriorityIntelligencePage: React.FC = () => {
  const { user } = useAuth();
  const toast = useToast();
  const isOfficer = user?.role !== 'citizen';

  const [analytics, setAnalytics] = useState<PriorityAnalytics | null>(null);
  const [items, setItems] = useState<PriorityItem[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [loading, setLoading] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(false);

  // Filters
  const [levelFilter, setLevelFilter] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
  const [locationFilter, setLocationFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [search, setSearch] = useState('');
  const [includeResolved, setIncludeResolved] = useState(false);

  // Selected drawer item
  const [selected, setSelected] = useState<PriorityItem | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [overrideLevel, setOverrideLevel] = useState<'P0' | 'P1' | 'P2' | 'P3'>('P1');
  const [overrideScore, setOverrideScore] = useState<string>('');
  const [overrideReason, setOverrideReason] = useState('');
  const [actionBusy, setActionBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const p = new URLSearchParams();
      if (levelFilter) p.set('priority_level', levelFilter);
      if (deptFilter) p.set('department_id', deptFilter);
      if (locationFilter.trim()) p.set('location', locationFilter.trim());
      if (statusFilter) p.set('status', statusFilter);
      if (dateFrom) p.set('date_from', dateFrom);
      if (search.trim()) p.set('search', search.trim());
      if (includeResolved) p.set('include_resolved', 'true');

      const [an, q] = await Promise.all([
        apiFetch<PriorityAnalytics>('/api/priority/analytics'),
        apiFetch<{ items: PriorityItem[] }>(`/api/priority/queue?${p.toString()}`),
      ]);
      setAnalytics(an);
      setItems(q.items || []);
    } catch (err: any) {
      toast.push(err.message || 'Could not load Priority Intelligence.', 'error');
    } finally {
      setLoading(false);
    }
  }, [levelFilter, deptFilter, locationFilter, statusFilter, dateFrom, search, includeResolved]);

  useEffect(() => {
    apiFetch<Department[]>('/api/public/departments').then(setDepartments).catch(() => []);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const isLive = useRealtimeUpdates(load);

  useEffect(() => {
    if (!autoRefresh) return;
    const t = window.setInterval(load, 30000);
    return () => window.clearInterval(t);
  }, [autoRefresh, load]);

  const openDetail = async (item: PriorityItem) => {
    setSelected(item);
    setOverrideLevel(item.priority_level);
    setOverrideScore(String(item.priority_score));
    setOverrideReason('');
    try {
      const h = await apiFetch<HistoryEntry[]>(`/api/priority/grievances/${item.id}/history`);
      setHistory(h);
    } catch {
      setHistory([]);
    }
  };

  const handlePriorityAction = async (action: 'approve' | 'override') => {
    if (!selected) return;
    if (action === 'override' && overrideReason.trim().length < 5) {
      toast.push('Please enter a reason (at least 5 characters) to override AI priority.', 'error');
      return;
    }
    setActionBusy(true);
    try {
      const updated = await apiFetch<PriorityItem>(`/api/priority/grievances/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          action,
          priority_level: action === 'override' ? overrideLevel : undefined,
          priority_score: action === 'override' && overrideScore ? Number(overrideScore) : undefined,
          reason: overrideReason.trim(),
        }),
      });
      setSelected(updated);
      setOverrideReason('');
      toast.push(
        action === 'approve'
          ? `AI priority ${updated.priority_level} approved.`
          : `Priority overridden to ${updated.priority_level}. Citizen notified.`,
        'success'
      );
      const h = await apiFetch<HistoryEntry[]>(`/api/priority/grievances/${updated.id}/history`);
      setHistory(h);
      await load();
    } catch (err: any) {
      toast.push(err.message || 'Priority update failed.', 'error');
    } finally {
      setActionBusy(false);
    }
  };

  const handleReevaluate = async () => {
    if (!selected) return;
    setActionBusy(true);
    try {
      const updated = await apiFetch<PriorityItem>(`/api/priority/grievances/${selected.id}/evaluate`, {
        method: 'POST',
      });
      setSelected(updated);
      setOverrideLevel(updated.priority_level);
      setOverrideScore(String(updated.priority_score));
      const h = await apiFetch<HistoryEntry[]>(`/api/priority/grievances/${updated.id}/history`);
      setHistory(h);
      toast.push(`Re-evaluated: ${updated.priority_level} (${updated.priority_score}/100)`, 'success');
      await load();
    } catch (err: any) {
      toast.push(err.message || 'Re-evaluation failed.', 'error');
    } finally {
      setActionBusy(false);
    }
  };

  if (loading && !analytics) return <LoadingSkeleton rows={6} />;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 text-[12px] font-medium px-2.5 py-0.5 rounded-full bg-blue-50 text-[#6D8196] border border-blue-200">
            <Sparkles className="w-3.5 h-3.5" /> Voxora AI Priority Intelligence
          </div>
          <h1 className="font-display text-[30px] sm:text-[34px] font-semibold text-[#4A4A4A]">
            Priority <span className="vxr-highlight">Intelligence</span>
          </h1>
          <p className="text-[14px] text-[#6E6E6E] max-w-2xl">
            {isOfficer
              ? 'Weighted 6-factor urgency scoring (0–100) with emergency overrides and auditable officer review.'
              : 'Transparent urgency assessment for your own submitted complaints — showing how VOXORA prioritizes every issue fairly.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 h-8 rounded-full border ${
              isLive
                ? 'bg-emerald-50 text-[#15803D] border-emerald-200'
                : 'bg-slate-50 text-slate-600 border-[#CBCBCB]'
            }`}
          >
            <span className={`w-1.5 h-1.5 rounded-full ${isLive ? 'bg-[#15803D] animate-pulse' : 'bg-slate-400'}`} />
            {isLive ? 'Live' : 'Syncing'}
          </span>
          <label className="inline-flex items-center gap-1.5 text-[12px] text-[#4A4A4A] bg-white border border-[#CBCBCB] rounded-[8px] px-3 h-9 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
              className="rounded"
            />
            Auto-refresh (30s)
          </label>
          <button
            onClick={load}
            className="inline-flex items-center gap-1.5 px-3.5 h-9 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[13px] font-medium hover:bg-[#363636] transition"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {/* Fairness & Ethics Notice */}
      <div className="rounded-[10px] border border-[#CBCBCB] bg-white px-4 py-3 text-[12px] text-[#4A4A4A] flex items-start gap-2.5">
        <ShieldCheck className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" />
        <span>
          <strong>Fairness Guardrail:</strong> Priority scores (0–100) evaluate <strong>Severity (25%)</strong>,{' '}
          <strong>Public Safety (25%)</strong>, <strong>People Affected (20%)</strong>,{' '}
          <strong>Health/Environment (15%)</strong>, <strong>Duration/SLA (10%)</strong>, and{' '}
          <strong>Emergency Override (5%)</strong> — never citizen identity, caste, religion, gender, political affiliation, or economic status.
        </span>
      </div>

      {/* KPI Cards */}
      {analytics && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {[
            { label: 'Total Analysed', value: analytics.kpis.total_analysed, cls: 'text-[#4A4A4A]', filter: '' },
            { label: 'P0 – Critical', value: analytics.kpis.P0, cls: 'text-[#B91C1C]', filter: 'P0' },
            { label: 'P1 – High', value: analytics.kpis.P1, cls: 'text-[#B45309]', filter: 'P1' },
            { label: 'P2 – Medium', value: analytics.kpis.P2, cls: 'text-[#6D8196]', filter: 'P2' },
            { label: 'P3 – Low', value: analytics.kpis.P3, cls: 'text-[#15803D]', filter: 'P3' },
            { label: 'Awaiting Action', value: analytics.kpis.awaiting_action, cls: 'text-[#4A4A4A]', filter: '' },
          ].map((k) => {
            const active = levelFilter !== '' && levelFilter === k.filter;
            return (
              <button
                key={k.label}
                type="button"
                onClick={() => setLevelFilter(k.filter === levelFilter ? '' : k.filter)}
                className={`vxr-card-interactive text-left rounded-[12px] border bg-white p-4 transition ${
                  active ? 'border-[#6D8196] ring-1 ring-[#6D8196]' : 'border-[#CBCBCB]'
                }`}
              >
                <div className={`text-[26px] font-semibold tabular-nums ${k.cls}`}>{k.value}</div>
                <div className="text-[12px] text-[#6E6E6E] mt-0.5">{k.label}</div>
              </button>
            );
          })}
        </div>
      )}

      {/* Charts */}
      {analytics && (
        <div className={`grid grid-cols-1 gap-5 ${isOfficer ? 'lg:grid-cols-2' : ''}`}>
          <div className="rounded-[12px] border border-[#CBCBCB] bg-white p-5 space-y-3">
            <h2 className="text-[16px] font-semibold text-[#4A4A4A]">Priority Distribution (P0–P3)</h2>
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.distribution}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E5E7EB" />
                  <XAxis dataKey="level" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                    {analytics.distribution.map((entry) => (
                      <Cell key={entry.code} fill={LEVEL_STYLES[entry.code]?.bar || '#6D8196'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {isOfficer && (
            <div className="rounded-[12px] border border-[#CBCBCB] bg-white p-5 space-y-3">
              <h2 className="text-[16px] font-semibold text-[#4A4A4A]">Department-Wise Priority Breakdown</h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics.by_department.slice(0, 7)}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E5E7EB" />
                    <XAxis dataKey="department" tick={{ fontSize: 10 }} interval={0} angle={-18} textAnchor="end" height={48} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="P0" stackId="a" fill="#DC2626" />
                    <Bar dataKey="P1" stackId="a" fill="#EA580C" />
                    <Bar dataKey="P2" stackId="a" fill="#6D8196" />
                    <Bar dataKey="P3" stackId="a" fill="#15803D" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Location-wise critical hotspots (Officer/Admin view) */}
      {isOfficer && analytics && analytics.by_location_critical.length > 0 && (
        <div className="rounded-[12px] border border-[#CBCBCB] bg-white p-5 space-y-3">
          <h2 className="text-[16px] font-semibold text-[#4A4A4A]">Location-Wise Critical & High Complaints (P0/P1)</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            {analytics.by_location_critical.map((loc) => (
              <button
                key={loc.location}
                type="button"
                onClick={() => setLocationFilter(locationFilter === loc.location ? '' : loc.location)}
                className={`rounded-[8px] border px-3.5 py-2.5 text-left transition ${
                  locationFilter === loc.location
                    ? 'border-[#B91C1C] bg-red-50'
                    : 'border-[#CBCBCB] bg-[#FFFFE3]/40 hover:border-[#6D8196]'
                }`}
              >
                <div className="text-[13px] font-medium text-[#4A4A4A] truncate">{loc.location}</div>
                <div className="text-[12px] text-[#B91C1C] font-semibold tabular-nums">
                  {loc.critical_high} P0/P1 open
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Filters Toolbar */}
      <div className="rounded-[12px] border border-[#CBCBCB] bg-white p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-[#6E6E6E] absolute left-3 top-3" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ID, title, category..."
            className="w-full h-10 pl-9 pr-3 rounded-[8px] border border-[#CBCBCB] text-[13px]"
          />
        </div>
        <select value={levelFilter} onChange={(e) => setLevelFilter(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] bg-white text-[13px]">
          <option value="">All Priorities</option>
          <option value="P0">P0 – Critical</option>
          <option value="P1">P1 – High</option>
          <option value="P2">P2 – Medium</option>
          <option value="P3">P3 – Low</option>
        </select>
        {isOfficer && (
          <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] bg-white text-[13px]">
            <option value="">All Departments</option>
            {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        )}
        <input
          value={locationFilter}
          onChange={(e) => setLocationFilter(e.target.value)}
          placeholder="Location / district..."
          className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] text-[13px]"
        />
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] bg-white text-[13px]">
          <option value="">Active Statuses</option>
          <option value="SUBMITTED">Submitted</option>
          <option value="ASSIGNED">Assigned</option>
          <option value="IN_PROGRESS">In Progress</option>
          <option value="NEEDS_INFO">Needs Info</option>
          <option value="ESCALATED">Escalated</option>
          <option value="RESOLVED">Resolved</option>
        </select>
        <div className="flex items-center gap-2 lg:col-span-6 pt-1">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="h-9 px-2.5 rounded-[8px] border border-[#CBCBCB] text-[12px]"
          />
          <label className="inline-flex items-center gap-1.5 text-[12px] text-[#6E6E6E] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={includeResolved}
              onChange={(e) => setIncludeResolved(e.target.checked)}
            />
            Include Resolved
          </label>
          <span className="ml-auto text-[12px] text-[#6E6E6E] tabular-nums">{items.length} complaint(s)</span>
        </div>
      </div>

      {/* Priority Queue Table */}
      <div className="rounded-[12px] border border-[#CBCBCB] bg-white overflow-x-auto">
        {items.length === 0 ? (
          <div className="p-8">
            <EmptyState title="No matching complaints" description="Adjust filters or submit a new complaint." />
          </div>
        ) : (
          <table className="w-full text-left text-[13px] border-collapse">
            <thead className="bg-[#F4F4DF] border-b border-[#CBCBCB] text-[11px] uppercase text-[#6E6E6E]">
              <tr>
                <th className="py-3 px-4 font-semibold">#</th>
                <th className="py-3 px-4 font-semibold">Complaint</th>
                <th className="py-3 px-4 font-semibold">Priority</th>
                <th className="py-3 px-4 font-semibold">Score</th>
                <th className="py-3 px-4 font-semibold">Impact</th>
                <th className="py-3 px-4 font-semibold">Department</th>
                <th className="py-3 px-4 font-semibold">Status</th>
                <th className="py-3 px-4 font-semibold">Submitted</th>
                <th className="py-3 px-4 font-semibold text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#CBCBCB]">
              {items.map((g) => {
                const st = LEVEL_STYLES[g.priority_level] || LEVEL_STYLES.P2;
                return (
                  <tr
                    key={g.id}
                    onClick={() => openDetail(g)}
                    className="hover:bg-[#FFFFE3]/60 cursor-pointer transition"
                  >
                    <td className="py-3 px-4 font-semibold tabular-nums text-[#6E6E6E]">{g.queue_rank}</td>
                    <td className="py-3 px-4 max-w-[260px]">
                      <div className="font-mono text-[11px] text-[#6E6E6E]">{g.tracking_id}</div>
                      <div className="font-medium text-[#4A4A4A] truncate">{g.title}</div>
                      <div className="text-[11px] text-[#6E6E6E] truncate">
                        {g.category} · {g.district}
                      </div>
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <span className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${st.badge}`}>
                        {g.emergency_flag && <AlertTriangle className="w-3 h-3" />}
                        {g.priority_level} – {st.short}
                      </span>
                      {g.needs_human_review && (
                        <div className="text-[10px] text-[#B45309] mt-0.5">Review Flag</div>
                      )}
                      {g.priority_overridden && (
                        <div className="text-[10px] text-[#6D8196] mt-0.5">Officer Override</div>
                      )}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <div className="font-semibold tabular-nums" style={{ color: st.color }}>
                        {g.priority_score}
                      </div>
                      <div className="w-16 h-1.5 rounded-full bg-slate-200 overflow-hidden mt-1">
                        <div className="h-full rounded-full" style={{ width: `${Math.min(100, g.priority_score)}%`, backgroundColor: st.bar }} />
                      </div>
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap text-[#4A4A4A] tabular-nums">
                      <span className="inline-flex items-center gap-1">
                        <Users className="w-3.5 h-3.5 text-[#6D8196]" /> ~{g.estimated_people_affected}
                      </span>
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap text-[#4A4A4A]">
                      {g.primary_department_name}
                      {g.is_multi_dept && (
                        <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded bg-blue-50 text-[#6D8196]">
                          Multi
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap"><StatusBadge status={g.status} /></td>
                    <td className="py-3 px-4 whitespace-nowrap text-[#6E6E6E] tabular-nums">{formatDate(g.created_at)}</td>
                    <td className="py-3 px-4 text-right">
                      <span className="inline-flex items-center gap-1 text-[12px] font-medium text-[#6D8196]">
                        Explain <ArrowRight className="w-3.5 h-3.5" />
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Explanation & Review Drawer */}
      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/40" onClick={() => setSelected(null)}>
          <aside
            className="w-full max-w-lg h-full bg-white border-l border-[#CBCBCB] overflow-y-auto p-6 space-y-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-[12px] font-mono text-[#6E6E6E]">{selected.tracking_id}</div>
                <h2 className="font-display text-[22px] font-semibold text-[#4A4A4A] mt-0.5">{selected.title}</h2>
              </div>
              <button
                onClick={() => setSelected(null)}
                className="p-1.5 rounded-[8px] border border-[#CBCBCB] text-[#4A4A4A]"
                aria-label="Close panel"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span className={`inline-flex items-center gap-1 text-[12px] font-semibold px-3 py-1 rounded-full border ${LEVEL_STYLES[selected.priority_level].badge}`}>
                {selected.priority_label}
              </span>
              <span className="text-[14px] font-semibold text-[#4A4A4A] tabular-nums">
                Score: {selected.priority_score} / 100
              </span>
              {selected.emergency_flag && (
                <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-red-50 text-[#B91C1C] border border-red-200">
                  Emergency Override
                </span>
              )}
              {selected.needs_human_review && (
                <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-orange-50 text-[#B45309] border border-orange-200">
                  Flagged for Human Review
                </span>
              )}
            </div>

            <div className="rounded-[10px] border border-[#CBCBCB] bg-[#FFFFE3]/50 p-4 space-y-2 text-[13px]">
              <div>
                <strong className="text-[#4A4A4A]">AI Explanation:</strong>{' '}
                <span className="text-[#6E6E6E]">{selected.explanation}</span>
              </div>
              <div>
                <strong className="text-[#4A4A4A]">Estimated People Affected:</strong>{' '}
                <span className="text-[#6E6E6E] tabular-nums">~{selected.estimated_people_affected} citizens</span>
              </div>
              <div>
                <strong className="text-[#4A4A4A]">Recommended Next Action:</strong>{' '}
                <span className="text-[#4A4A4A]">{selected.recommended_action}</span>
              </div>
              <div>
                <strong className="text-[#4A4A4A]">Department(s):</strong>{' '}
                <span className="text-[#6E6E6E]">
                  {selected.subtask_depts.length > 0
                    ? selected.subtask_depts.join(' → ')
                    : selected.primary_department_name}
                </span>
              </div>
            </div>

            {/* 6 Weighted Factor Bars */}
            <div className="space-y-2.5">
              <h3 className="text-[14px] font-semibold text-[#4A4A4A]">Weighted Scoring Breakdown</h3>
              {Object.entries(FACTOR_LABELS).map(([key, label]) => {
                const f = selected.factors?.[key];
                const score = f?.score ?? 0;
                const weight = f?.weight ?? 0;
                return (
                  <div key={key} className="space-y-1">
                    <div className="flex justify-between text-[12px]">
                      <span className="text-[#4A4A4A] font-medium">{label} ({weight}%)</span>
                      <span className="tabular-nums text-[#6E6E6E]">{score}/100</span>
                    </div>
                    <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{
                          width: `${Math.min(100, score)}%`,
                          backgroundColor: score >= 75 ? '#DC2626' : score >= 50 ? '#EA580C' : '#6D8196',
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Officer Approve / Override Controls */}
            {isOfficer && selected.can_modify && (
              <div className="rounded-[10px] border border-[#CBCBCB] p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-[14px] font-semibold text-[#4A4A4A]">Officer Review & Override</h3>
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={handleReevaluate}
                    className="text-[12px] font-medium text-[#6D8196] hover:underline"
                  >
                    Re-evaluate AI
                  </button>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <select
                    value={overrideLevel}
                    onChange={(e) => setOverrideLevel(e.target.value as 'P0' | 'P1' | 'P2' | 'P3')}
                    className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] bg-white text-[13px]"
                  >
                    <option value="P0">P0 – Critical</option>
                    <option value="P1">P1 – High</option>
                    <option value="P2">P2 – Medium</option>
                    <option value="P3">P3 – Low</option>
                  </select>
                  <input
                    type="number"
                    min={0}
                    max={100}
                    value={overrideScore}
                    onChange={(e) => setOverrideScore(e.target.value)}
                    placeholder="Score (0–100)"
                    className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] text-[13px] tabular-nums"
                  />
                </div>
                <textarea
                  rows={2}
                  value={overrideReason}
                  onChange={(e) => setOverrideReason(e.target.value)}
                  placeholder="Mandatory reason for manual priority override..."
                  className="w-full px-3 py-2 rounded-[8px] border border-[#CBCBCB] text-[13px]"
                />
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => handlePriorityAction('approve')}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 h-10 rounded-[8px] bg-[#15803D] text-white text-[13px] font-medium hover:bg-emerald-800 disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-4 h-4" /> Approve AI
                  </button>
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => handlePriorityAction('override')}
                    className="flex-1 h-10 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[13px] font-medium hover:bg-[#363636] disabled:opacity-50"
                  >
                    Override Priority
                  </button>
                </div>
              </div>
            )}

            <Link
              to={isOfficer ? `/gov/grievances/${selected.id}` : `/citizen/grievances/${selected.id}`}
              className="w-full inline-flex items-center justify-center gap-2 h-10 rounded-[8px] border border-[#CBCBCB] text-[13px] font-medium text-[#4A4A4A] hover:border-[#6D8196]"
            >
              Open Full Complaint <ArrowRight className="w-4 h-4" />
            </Link>

            {/* Priority Audit History */}
            <div className="space-y-2 pt-2 border-t border-[#CBCBCB]">
              <h3 className="text-[14px] font-semibold text-[#4A4A4A] inline-flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-[#6D8196]" /> Priority History
              </h3>
              {history.length === 0 ? (
                <p className="text-[12px] text-[#6E6E6E]">No priority history logged yet.</p>
              ) : (
                <div className="space-y-2">
                  {history.map((h) => (
                    <div key={h.id} className="rounded-[8px] border border-[#CBCBCB] p-2.5 text-[12px] space-y-0.5">
                      <div className="flex justify-between gap-2">
                        <span className="font-semibold text-[#4A4A4A]">
                          {h.old_level ? `${h.old_level} → ` : ''}
                          {h.new_level} ({h.new_score})
                        </span>
                        <span className="text-[#6E6E6E] tabular-nums">{formatDateTime(h.created_at)}</span>
                      </div>
                      <div className="text-[#6E6E6E]">
                        {h.changed_by_name} · {h.change_type.replace('_', ' ')}
                      </div>
                      {h.reason && <div className="text-[#4A4A4A]">{h.reason}</div>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
};
