import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Download, Printer, RefreshCw, Search } from 'lucide-react';
import { apiFetch, downloadProtectedFile } from '../../api';
import { EmptyState, formatDate, LoadingSkeleton, PriorityBadge, StatusBadge } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { INDIAN_STATES, type Department, type GrievanceSummary } from '../../types';

const ADMIN_TABS = [
  { key: 'all', label: 'All' },
  { key: 'new', label: 'Newly Registered' },
  { key: 'unassigned', label: 'Unassigned' },
  { key: 'misrouted', label: 'Misrouted' },
  { key: 'multi_dept', label: 'Multi-Dept' },
  { key: 'pending_ack', label: 'Pending' },
  { key: 'in_progress', label: 'In Progress' },
  { key: 'completed', label: 'Resolved' },
  { key: 'reopened', label: 'Reopened' },
  { key: 'escalated', label: 'Escalated' },
  { key: 'overdue', label: 'Overdue' },
];

export const AllComplaintsAdminPage: React.FC = () => {
  const { user } = useAuth();
  const [items, setItems] = useState<GrievanceSummary[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [dayCounts, setDayCounts] = useState<Record<string, number>>({});
  const [priorityCounts, setPriorityCounts] = useState<Record<string, number>>({});
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [depts, setDepts] = useState<Department[]>([]);

  const [bucket, setBucket] = useState('all');
  const [deptId, setDeptId] = useState('');
  const [stateVal, setStateVal] = useState('');
  const [priority, setPriority] = useState('');
  const [dayFilter, setDayFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState('priority');
  const [page, setPage] = useState(1);
  const limit = 20;

  useEffect(() => {
    apiFetch<Department[]>('/api/public/departments').then(setDepts).catch(() => []);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const p = new URLSearchParams();
      p.set('page', String(page));
      p.set('limit', String(limit));
      p.set('sort', sort);
      if (bucket !== 'all') p.set('bucket', bucket);
      if (deptId && user?.role === 'super_admin') p.set('department_id', deptId);
      if (stateVal) p.set('state', stateVal);
      if (priority) p.set('priority', priority);
      if (dayFilter) p.set('day_filter', dayFilter);
      if (dateFrom) p.set('date_from', dateFrom);
      if (dateTo) p.set('date_to', dateTo);
      if (search.trim()) p.set('search', search.trim());
      const res = await apiFetch<{
        total: number;
        counts: Record<string, number>;
        priority_counts: Record<string, number>;
        day_counts: Record<string, number>;
        items: GrievanceSummary[];
      }>(`/api/grievances?${p.toString()}`);
      setItems(res.items);
      setTotal(res.total);
      setCounts(res.counts || {});
      setPriorityCounts(res.priority_counts || {});
      setDayCounts(res.day_counts || {});
    } finally {
      setLoading(false);
    }
  }, [page, sort, bucket, deptId, stateVal, priority, dayFilter, dateFrom, dateTo, search, user?.role]);

  useEffect(() => {
    load();
  }, [load]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold text-[#0B1F3A]">All Citizen Complaints</h1>
          <p className="text-[14px] text-slate-600 mt-0.5">
            Cross-department monitoring, AI routing review, multi-dept task codes, and SLA accountability.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={load} className="inline-flex items-center gap-1.5 px-3 h-10 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button onClick={() => window.print()} className="inline-flex items-center gap-1.5 px-3 h-10 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium">
            <Printer className="w-3.5 h-3.5" /> Print
          </button>
          <button
            onClick={() => downloadProtectedFile('/api/analytics/export-csv', 'voxora_all_complaints.csv')}
            className="inline-flex items-center gap-1.5 px-4 h-10 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium"
          >
            <Download className="w-4 h-4" /> Export CSV
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2">
        {ADMIN_TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => {
              setBucket(t.key);
              setPage(1);
            }}
            className={`px-3 h-8 rounded-full text-[12px] font-medium border transition tabular-nums ${
              bucket === t.key ? 'bg-[#0B1F3A] text-white border-[#0B1F3A]' : 'bg-white text-slate-700 border-[#E2E8F0]'
            }`}
          >
            {t.label} ({counts[t.key] ?? 0})
          </button>
        ))}
      </div>

      {/* Day-to-Day Quick Filter */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[12px] font-medium text-slate-500 mr-1">Day-to-Day:</span>
        {[
          { k: '', l: 'All Days' },
          { k: 'today', l: `Today (${dayCounts.today ?? 0})` },
          { k: 'yesterday', l: `Yesterday (${dayCounts.yesterday ?? 0})` },
          { k: '7d', l: `Last 7 Days (${dayCounts['7d'] ?? 0})` },
          { k: '30d', l: `Last 30 Days (${dayCounts['30d'] ?? 0})` },
        ].map((d) => (
          <button
            key={d.k || 'all'}
            onClick={() => { setDayFilter(d.k); setDateFrom(''); setDateTo(''); setPage(1); }}
            className={`px-3 h-8 rounded-full text-[12px] font-medium border transition tabular-nums ${
              dayFilter === d.k && !dateFrom && !dateTo
                ? 'bg-[#1D4ED8] text-white border-[#1D4ED8]'
                : 'bg-white text-slate-700 border-[#E2E8F0] hover:border-[#1D4ED8]'
            }`}
          >
            {d.l}
          </button>
        ))}
      </div>

      {/* Filter bar */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              placeholder="Search ID, title, citizen, ward..."
              className="w-full h-10 pl-9 pr-3 rounded-[8px] border border-[#E2E8F0] text-[13px]"
            />
          </div>
          {user?.role === 'super_admin' && (
            <select value={deptId} onChange={(e) => { setDeptId(e.target.value); setPage(1); }} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
              <option value="">All Departments</option>
              {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          )}
          <select value={stateVal} onChange={(e) => { setStateVal(e.target.value); setPage(1); }} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="">All States</option>
            {INDIAN_STATES.map((s) => <option key={s}>{s}</option>)}
          </select>
          <select value={priority} onChange={(e) => { setPriority(e.target.value); setPage(1); }} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="">All Priorities</option>
            <option value="CRITICAL,HIGH">Critical & High</option>
            <option value="CRITICAL">Critical ({priorityCounts.CRITICAL ?? 0})</option>
            <option value="HIGH">High ({priorityCounts.HIGH ?? 0})</option>
            <option value="MEDIUM">Medium ({priorityCounts.MEDIUM ?? 0})</option>
            <option value="LOW">Low ({priorityCounts.LOW ?? 0})</option>
          </select>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="text-[12px] text-slate-500">Custom dates:</span>
          <input type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setDayFilter(''); setPage(1); }} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]" aria-label="From date" />
          <input type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setDayFilter(''); setPage(1); }} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]" aria-label="To date" />
          {(dayFilter || dateFrom || dateTo || priority || deptId || stateVal || search) && (
            <button
              onClick={() => { setDayFilter(''); setDateFrom(''); setDateTo(''); setPriority(''); setDeptId(''); setStateVal(''); setSearch(''); setBucket('all'); setPage(1); }}
              className="px-3 h-9 rounded-[8px] border border-[#E2E8F0] text-[12px] text-slate-600 hover:text-[#0B1F3A]"
            >
              Clear filters
            </button>
          )}
        </div>
      </div>

      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-5">
        <div className="flex justify-end mb-3">
          <select value={sort} onChange={(e) => setSort(e.target.value)} className="h-8 px-2.5 rounded-[6px] border border-[#E2E8F0] bg-white text-[12px]">
            <option value="newest">Sort: Newest</option>
            <option value="priority">Sort: Priority</option>
            <option value="sla_due">Sort: SLA Target</option>
            <option value="oldest">Sort: Oldest</option>
          </select>
        </div>

        {loading ? (
          <LoadingSkeleton rows={6} />
        ) : items.length === 0 ? (
          <EmptyState title="No citizen complaints found" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[13px]">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[12px] text-slate-500 uppercase">
                  <th className="py-2.5 pr-3 font-medium">Parent ID</th>
                  <th className="py-2.5 pr-3 font-medium">Title & Flags</th>
                  <th className="py-2.5 pr-3 font-medium">Dept / Task Codes</th>
                  <th className="py-2.5 pr-3 font-medium">Officer</th>
                  <th className="py-2.5 pr-3 font-medium">Priority</th>
                  <th className="py-2.5 pr-3 font-medium">Status</th>
                  <th className="py-2.5 font-medium">SLA</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {items.map((g) => (
                  <tr key={g.id} className="hover:bg-[#F8FAFC] align-top">
                    <td className="py-3 pr-3 whitespace-nowrap">
                      <Link to={`/gov/grievances/${g.id}`} className="font-semibold text-[#1D4ED8] hover:underline tabular-nums">
                        {g.tracking_id}
                      </Link>
                      <div className="text-[12px] text-slate-500 tabular-nums">{formatDate(g.created_at)}</div>
                    </td>
                    <td className="py-3 pr-3 max-w-xs">
                      <Link to={`/gov/grievances/${g.id}`} className="font-medium text-[#0B1F3A] hover:text-[#1D4ED8]">
                        {g.title}
                      </Link>
                      <div className="flex flex-wrap gap-1 mt-1">
                        {g.is_misrouted && <span className="text-[12px] px-1.5 py-0.5 rounded bg-orange-50 text-orange-800 border border-orange-200">Misrouted</span>}
                        {g.verify_ai_badge && <span className="text-[12px] px-1.5 py-0.5 rounded bg-orange-50 text-orange-800">Verify AI</span>}
                        {g.is_multi_dept && <span className="text-[12px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-800">Multi-Dept</span>}
                      </div>
                    </td>
                    <td className="py-3 pr-3">
                      <div className="font-medium text-slate-700">{g.primary_department_name}</div>
                      {g.subtasks_preview && g.subtasks_preview.length > 0 && (
                        <div className="mt-1 space-y-0.5">
                          {g.subtasks_preview.map((s) => (
                            <div key={s.id} className={`text-[12px] tabular-nums ${s.is_overdue ? 'text-[#DC2626] font-medium' : 'text-slate-500'}`}>
                              {s.task_code} · {s.status.replace(/_/g, ' ')}
                            </div>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="py-3 pr-3 text-slate-600 whitespace-nowrap">
                      {g.assigned_officer_name || <span className="text-[#EA580C] font-medium">Unassigned</span>}
                    </td>
                    <td className="py-3 pr-3"><PriorityBadge priority={g.priority} /></td>
                    <td className="py-3 pr-3"><StatusBadge status={g.status} /></td>
                    <td className={`py-3 whitespace-nowrap tabular-nums text-[12px] ${g.is_overdue ? 'text-[#DC2626] font-medium' : 'text-slate-600'}`}>
                      {formatDate(g.sla_due_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex items-center justify-between pt-4 mt-4 border-t border-[#E2E8F0] text-[13px] text-slate-600">
          <span className="tabular-nums">Total: {total} · Page {page} / {totalPages}</span>
          <div className="flex items-center gap-2">
            <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="inline-flex items-center gap-1 px-3 h-8 rounded-[6px] border border-[#E2E8F0] disabled:opacity-40"><ChevronLeft className="w-4 h-4" /> Prev</button>
            <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="inline-flex items-center gap-1 px-3 h-8 rounded-[6px] border border-[#E2E8F0] disabled:opacity-40">Next <ChevronRight className="w-4 h-4" /></button>
          </div>
        </div>
      </div>
    </div>
  );
};
