import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Check, RefreshCw, Search, X } from 'lucide-react';
import { apiFetch } from '../../api';
import { EmptyState, LoadingSkeleton, PriorityBadge, StatusBadge, useToast } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useRealtimeUpdates } from '../../hooks/useRealtimeUpdates';

interface DeptSummary {
  id: number;
  name: string;
  open: number;
  resolved: number;
  urgent: number;
}

interface UrgencyItem {
  id: number;
  tracking_id: string;
  title: string;
  primary_department_name: string;
  district: string;
  ward: string;
  priority: string;
  status: string;
  is_overdue: boolean;
  subtask_depts: string[];
  urgency_score: number;
  urgency_rank: number | null;
  can_update: boolean;
}

export const GovDashboard: React.FC = () => {
  const { user } = useAuth();
  const toast = useToast();

  const [departments, setDepartments] = useState<DeptSummary[]>([]);
  const [items, setItems] = useState<UrgencyItem[]>([]);
  const [selectedDeptId, setSelectedDeptId] = useState<string>('');
  const [showSolved, setShowSolved] = useState(false);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const p = new URLSearchParams();
      if (selectedDeptId) p.set('department_id', selectedDeptId);
      if (showSolved) p.set('include_resolved', 'true');
      const res = await apiFetch<{ departments: DeptSummary[]; items: UrgencyItem[] }>(
        `/api/grievances/urgency-queue?${p.toString()}`
      );
      setDepartments(res.departments || []);
      setItems(res.items || []);
    } catch (e: any) {
      if (!silent) toast.push(e.message || 'Could not load queue.', 'error');
    } finally {
      if (!silent) setLoading(false);
    }
  }, [selectedDeptId, showSolved]);

  useEffect(() => {
    load();
  }, [load]);

  const isLive = useRealtimeUpdates(() => load(true));

  const setStatus = async (item: UrgencyItem, status: 'IN_PROGRESS' | 'RESOLVED') => {
    setBusyId(item.id);
    try {
      await apiFetch(`/api/grievances/${item.id}/status`, {
        method: 'POST',
        body: JSON.stringify({
          status,
          note:
            status === 'RESOLVED'
              ? `Solved by ${user?.full_name || 'Officer'}.`
              : `Not solved yet — in progress.`,
        }),
      });
      toast.push(
        status === 'RESOLVED' ? `${item.tracking_id} Solved · Citizen notified` : `${item.tracking_id} Marked Not Solved`,
        'success'
      );
      await load();
    } catch (e: any) {
      toast.push(e.message || 'Complete open sub-tasks first.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const filtered = items.filter((g) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      g.tracking_id.toLowerCase().includes(q) ||
      g.title.toLowerCase().includes(q) ||
      g.primary_department_name.toLowerCase().includes(q) ||
      g.district.toLowerCase().includes(q)
    );
  });

  const totalOpen = departments.reduce((s, d) => s + d.open, 0);
  const totalUrgent = departments.reduce((s, d) => s + d.urgent, 0);
  const totalSolved = departments.reduce((s, d) => s + d.resolved, 0);

  return (
    <div className="space-y-6">
      {/* Minimal Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-[30px] font-bold tracking-tight text-[#0B1F3A]">
            Solve Queue
          </h1>
          <p className="text-[13px] text-slate-500">Ranked by urgency · Most critical first</p>
        </div>
        <div className="flex items-center gap-2">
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
          <button
            onClick={() => load()}
            className="inline-flex items-center gap-1.5 px-3.5 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A] hover:border-[#0B1F3A] transition"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {/* 3 Minimal Counters */}
      <div className="grid grid-cols-3 gap-3 sm:gap-4">
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#0B1F3A] tabular-nums">{totalOpen}</div>
          <div className="text-[12px] text-slate-500">Open</div>
        </div>
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#DC2626] tabular-nums">{totalUrgent}</div>
          <div className="text-[12px] text-slate-500">Urgent</div>
        </div>
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#15803D] tabular-nums">{totalSolved}</div>
          <div className="text-[12px] text-slate-500">Solved</div>
        </div>
      </div>

      {/* Clean Toolbar: Search + Dept Dropdown + Solved Toggle */}
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ID, problem, area..."
            className="w-full h-10 pl-9 pr-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px]"
          />
        </div>
        <select
          value={selectedDeptId}
          onChange={(e) => setSelectedDeptId(e.target.value)}
          aria-label="Filter department"
          className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A]"
        >
          <option value="">All Departments ({totalOpen})</option>
          {departments.map((d) => (
            <option key={d.id} value={String(d.id)}>
              {d.name} ({d.open})
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={() => setShowSolved((v) => !v)}
          className={`px-3.5 h-10 rounded-[8px] text-[13px] font-medium border transition ${
            showSolved
              ? 'bg-[#0F172A] text-white border-[#0F172A]'
              : 'bg-white text-slate-700 border-[#E2E8F0]'
          }`}
        >
          {showSolved ? 'Hide Solved' : 'Show Solved'}
        </button>
      </div>

      {/* Minimal Ranked Cards */}
      {loading ? (
        <LoadingSkeleton rows={5} />
      ) : filtered.length === 0 ? (
        <EmptyState title="No problems in queue" />
      ) : (
        <div className="space-y-2.5">
          {filtered.map((g) => (
            <div
              key={g.id}
              className="group rounded-[12px] border border-[#E2E8F0] bg-white px-4 py-3.5 hover:border-slate-400 transition flex flex-col sm:flex-row sm:items-center justify-between gap-3"
            >
              <div className="flex items-center gap-3.5 min-w-0">
                <div
                  className={`w-10 h-10 rounded-[10px] shrink-0 flex items-center justify-center text-[13px] font-semibold tabular-nums ${
                    g.status === 'RESOLVED'
                      ? 'bg-emerald-50 text-[#15803D]'
                      : g.urgency_rank && g.urgency_rank <= 3
                      ? 'bg-[#DC2626] text-white'
                      : 'bg-[#0F172A] text-white'
                  }`}
                >
                  {g.urgency_rank ? `#${g.urgency_rank}` : '✓'}
                </div>

                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[15px] font-semibold text-[#0B1F3A] truncate">{g.title}</span>
                    <PriorityBadge priority={g.priority} />
                    {g.status === 'RESOLVED' && <StatusBadge status="RESOLVED" />}
                  </div>
                  <div className="text-[12px] text-slate-500 truncate">
                    <span className="tabular-nums font-medium">{g.tracking_id}</span>
                    {' · '}
                    <span>{g.primary_department_name}</span>
                    {g.subtask_depts.length > 1 && ` +${g.subtask_depts.length - 1}`}
                    {' · '}
                    <span>{g.ward || g.district}</span>
                    {g.is_overdue && <span className="text-[#DC2626] font-medium"> · Overdue</span>}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {g.can_update && g.status !== 'RESOLVED' && (
                  <>
                    <button
                      disabled={busyId === g.id}
                      onClick={() => setStatus(g, 'IN_PROGRESS')}
                      title="Mark Not Solved"
                      className="inline-flex items-center gap-1 px-3 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[12px] font-medium text-slate-700 hover:border-slate-500 disabled:opacity-50"
                    >
                      <X className="w-3.5 h-3.5" /> Not Solved
                    </button>
                    <button
                      disabled={busyId === g.id}
                      onClick={() => setStatus(g, 'RESOLVED')}
                      title="Mark Solved"
                      className="inline-flex items-center gap-1 px-3.5 h-9 rounded-[8px] bg-[#15803D] text-white text-[12px] font-medium hover:bg-emerald-800 disabled:opacity-50"
                    >
                      <Check className="w-3.5 h-3.5" /> Solved
                    </button>
                  </>
                )}
                <Link
                  to={`/gov/grievances/${g.id}`}
                  aria-label="Open complaint"
                  className="inline-flex items-center justify-center w-9 h-9 rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] text-[#0B1F3A] hover:border-[#0B1F3A] transition"
                >
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
