import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Camera,
  ChevronLeft,
  ChevronRight,
  LayoutGrid,
  List,
  MapPin,
  Mic,
  RefreshCw,
  Search,
} from 'lucide-react';
import { apiFetch } from '../../api';
import { EmptyState, formatDate, LoadingSkeleton, PriorityBadge, StatusBadge } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useRealtimeUpdates } from '../../hooks/useRealtimeUpdates';
import type { GrievanceSummary } from '../../types';

const BUCKETS = [
  { key: 'all', label: 'All' },
  { key: 'new', label: 'New' },
  { key: 'pending_ack', label: 'Pending Ack' },
  { key: 'accepted', label: 'Accepted' },
  { key: 'in_progress', label: 'In Progress' },
  { key: 'completed', label: 'Completed' },
  { key: 'overdue', label: 'Overdue' },
  { key: 'critical_high', label: 'Critical / High' },
];

export const ReceivedComplaintsPage: React.FC = () => {
  const { user } = useAuth();
  const [items, setItems] = useState<GrievanceSummary[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [dayCounts, setDayCounts] = useState<Record<string, number>>({});
  const [priorityCounts, setPriorityCounts] = useState<Record<string, number>>({});
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [viewMode, setViewMode] = useState<'table' | 'cards'>('table');
  const [autoRefresh, setAutoRefresh] = useState(true);

  const [bucket, setBucket] = useState('all');
  const [priority, setPriority] = useState('');
  const [dayFilter, setDayFilter] = useState('');
  const [search, setSearch] = useState('');
  const [district, setDistrict] = useState('');
  const [mandal, setMandal] = useState('');
  const [ward, setWard] = useState('');
  const [category, setCategory] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [sort, setSort] = useState('priority');
  const [page, setPage] = useState(1);
  const limit = 15;

  const [options, setOptions] = useState<{ districts: string[]; mandals: string[]; wards: string[]; categories: string[] }>({
    districts: [],
    mandals: [],
    wards: [],
    categories: [],
  });

  useEffect(() => {
    apiFetch<any>('/api/grievances/filter-options').then(setOptions).catch(() => null);
  }, []);

  const fetchData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set('page', String(page));
      params.set('limit', String(limit));
      params.set('sort', sort);
      if (bucket && bucket !== 'all') params.set('bucket', bucket);
      if (priority) params.set('priority', priority);
      if (dayFilter) params.set('day_filter', dayFilter);
      if (search.trim()) params.set('search', search.trim());
      if (district) params.set('district', district);
      if (mandal) params.set('mandal', mandal);
      if (ward) params.set('ward', ward);
      if (category) params.set('category', category);
      if (dateFrom) params.set('date_from', dateFrom);
      if (dateTo) params.set('date_to', dateTo);

      const res = await apiFetch<{
        total: number;
        counts: Record<string, number>;
        priority_counts: Record<string, number>;
        day_counts: Record<string, number>;
        items: GrievanceSummary[];
      }>(`/api/grievances?${params.toString()}`);
      setItems(res.items);
      setTotal(res.total);
      setCounts(res.counts || {});
      setPriorityCounts(res.priority_counts || {});
      setDayCounts(res.day_counts || {});
    } finally {
      if (!silent) setLoading(false);
    }
  }, [page, sort, bucket, priority, dayFilter, search, district, mandal, ward, category, dateFrom, dateTo]);

  useRealtimeUpdates(() => {
    if (autoRefresh) fetchData(true);
  });

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  useEffect(() => {
    if (!autoRefresh) return;
    const t = setInterval(fetchData, 25000);
    return () => clearInterval(t);
  }, [autoRefresh, fetchData]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold text-[#0B1F3A]">Received Complaints</h1>
          <p className="text-[14px] text-slate-600 mt-0.5">
            {user?.role === 'officer'
              ? `Assigned to your desk & tasks — ${user.department_name || ''}`
              : user?.role === 'dept_admin'
              ? `All complaints routed to ${user.department_name || ''}`
              : 'Live complaints across all departments & jurisdictions'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="inline-flex items-center gap-1.5 text-[12px] text-slate-600 px-2.5 h-9 rounded-[8px] border border-[#E2E8F0] bg-white">
            <input type="checkbox" checked={autoRefresh} onChange={(e) => setAutoRefresh(e.target.checked)} />
            Live refresh (25s)
          </label>
          <button
            onClick={() => fetchData()}
            className="inline-flex items-center gap-1.5 px-3 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A] hover:border-[#1D4ED8]"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <div className="inline-flex rounded-[8px] border border-[#E2E8F0] bg-white p-0.5">
            <button
              onClick={() => setViewMode('table')}
              aria-label="Table view"
              className={`p-1.5 rounded-[6px] ${viewMode === 'table' ? 'bg-[#0B1F3A] text-white' : 'text-slate-500'}`}
            >
              <List className="w-4 h-4" />
            </button>
            <button
              onClick={() => setViewMode('cards')}
              aria-label="Card view"
              className={`p-1.5 rounded-[6px] ${viewMode === 'cards' ? 'bg-[#0B1F3A] text-white' : 'text-slate-500'}`}
            >
              <LayoutGrid className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Bucket chips */}
      <div className="flex flex-wrap gap-2">
        {BUCKETS.map((b) => (
          <button
            key={b.key}
            onClick={() => {
              setBucket(b.key);
              setPage(1);
            }}
            className={`px-3.5 h-9 rounded-full text-[13px] font-medium border transition tabular-nums ${
              bucket === b.key
                ? 'bg-[#1D4ED8] text-white border-[#1D4ED8]'
                : 'bg-white text-slate-700 border-[#E2E8F0] hover:border-[#1D4ED8]'
            }`}
          >
            {b.label} <span className="opacity-80 ml-1">({counts[b.key] ?? 0})</span>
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
                ? 'bg-[#0B1F3A] text-white border-[#0B1F3A]'
                : 'bg-white text-slate-700 border-[#E2E8F0] hover:border-[#1D4ED8]'
            }`}
          >
            {d.l}
          </button>
        ))}
      </div>

      {/* Filters */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-4 space-y-3">
        <div className="flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search Complaint ID, title, description, location..."
              className="w-full h-10 pl-9 pr-3 rounded-[8px] border border-[#E2E8F0] text-[14px]"
            />
          </div>
          <select value={priority} onChange={(e) => { setPriority(e.target.value); setPage(1); }} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="">All Priorities</option>
            <option value="CRITICAL,HIGH">Critical & High</option>
            <option value="CRITICAL">Critical ({priorityCounts.CRITICAL ?? 0})</option>
            <option value="HIGH">High ({priorityCounts.HIGH ?? 0})</option>
            <option value="MEDIUM">Medium ({priorityCounts.MEDIUM ?? 0})</option>
            <option value="LOW">Low ({priorityCounts.LOW ?? 0})</option>
          </select>
          <select value={sort} onChange={(e) => setSort(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="priority">Sort: Priority (Urgent First)</option>
            <option value="newest">Sort: Newest</option>
            <option value="oldest">Sort: Oldest</option>
            <option value="sla_due">Sort: SLA Deadline</option>
          </select>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <select value={district} onChange={(e) => { setDistrict(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="">All Districts</option>
            {options.districts.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
          <select value={mandal} onChange={(e) => { setMandal(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="">All Municipalities</option>
            {options.mandals.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
          <select value={ward} onChange={(e) => { setWard(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="">All Wards</option>
            {options.wards.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
          <select value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="">All Categories</option>
            {options.categories.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
          <input type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setDayFilter(''); setPage(1); }} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]" aria-label="From date" />
          <input type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setDayFilter(''); setPage(1); }} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]" aria-label="To date" />
        </div>
      </div>

      {/* Content */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-5">
        {loading ? (
          <LoadingSkeleton rows={6} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No complaints match the selected filters"
            description="Try clearing filters or switching to the All tab."
            action={
              <button
                onClick={() => {
                  setBucket('all');
                  setSearch('');
                  setDistrict('');
                  setMandal('');
                  setWard('');
                  setCategory('');
                  setDateFrom('');
                  setDateTo('');
                }}
                className="px-4 h-9 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium"
              >
                Reset Filters
              </button>
            }
          />
        ) : viewMode === 'table' ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[13px]">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[12px] text-slate-500 uppercase">
                  <th className="py-3 pr-3 font-medium">Complaint ID & Evidence</th>
                  <th className="py-3 pr-3 font-medium">Issue & Citizen</th>
                  <th className="py-3 pr-3 font-medium">Location</th>
                  <th className="py-3 pr-3 font-medium">Priority</th>
                  <th className="py-3 pr-3 font-medium">Parent Status</th>
                  <th className="py-3 font-medium">SLA Target</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {items.map((g) => (
                  <tr key={g.id} className="hover:bg-[#F8FAFC] align-top">
                    <td className="py-3 pr-3 whitespace-nowrap">
                      <Link to={`/gov/grievances/${g.id}`} className="font-semibold text-[#1D4ED8] hover:underline tabular-nums">
                        {g.tracking_id}
                      </Link>
                      <div className="flex items-center gap-2 mt-1 text-[12px] text-slate-500">
                        <span className="tabular-nums">{formatDate(g.created_at)}</span>
                        {(g.attachment_counts?.image ?? 0) > 0 && (
                          <span className="inline-flex items-center gap-0.5"><Camera className="w-3 h-3" /> {g.attachment_counts?.image}</span>
                        )}
                        {((g.attachment_counts?.audio ?? 0) > 0 || g.voice_transcript) && (
                          <span className="inline-flex items-center gap-0.5"><Mic className="w-3 h-3" /> Voice</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 pr-3 max-w-sm">
                      <Link to={`/gov/grievances/${g.id}`} className="font-medium text-[#0B1F3A] hover:text-[#1D4ED8] block">
                        {g.title}
                      </Link>
                      <p className="text-[12px] text-slate-500 line-clamp-1 mt-0.5">{g.description || g.voice_transcript}</p>
                      <div className="text-[12px] text-slate-500 mt-1">
                        {g.citizen_name ? `${g.citizen_name} · ${g.citizen_contact}` : g.primary_department_name}
                        {g.is_multi_dept && (
                          <span className="ml-2 px-1.5 py-0.5 rounded bg-blue-50 text-blue-800">Multi ({g.subtask_count})</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 pr-3 text-slate-600 whitespace-nowrap">
                      <div className="inline-flex items-center gap-1"><MapPin className="w-3.5 h-3.5 text-slate-400" /> {g.district}</div>
                      <div className="text-[12px] text-slate-500">{[g.mandal, g.ward].filter(Boolean).join(' · ') || '—'}</div>
                    </td>
                    <td className="py-3 pr-3"><PriorityBadge priority={g.priority} /></td>
                    <td className="py-3 pr-3 space-y-1">
                      <StatusBadge status={g.status} />
                      {!g.acknowledged_at && g.status !== 'RESOLVED' && (
                        <div className="text-[12px] text-[#EA580C]">Needs Ack</div>
                      )}
                    </td>
                    <td className={`py-3 whitespace-nowrap tabular-nums text-[12px] ${g.is_overdue ? 'text-[#DC2626] font-medium' : 'text-slate-600'}`}>
                      {formatDate(g.sla_due_at)}
                      {g.is_overdue && <div>Overdue</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {items.map((g) => (
              <Link
                key={g.id}
                to={`/gov/grievances/${g.id}`}
                className="rounded-[10px] border border-[#E2E8F0] p-4 bg-[#F8FAFC] hover:border-[#1D4ED8] transition space-y-2.5 block"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[13px] font-semibold text-[#1D4ED8] tabular-nums">{g.tracking_id}</span>
                  <div className="flex items-center gap-1.5">
                    <PriorityBadge priority={g.priority} />
                    <StatusBadge status={g.status} />
                  </div>
                </div>
                <div className="text-[15px] font-semibold text-[#0B1F3A]">{g.title}</div>
                <p className="text-[13px] text-slate-600 line-clamp-2">{g.description || g.voice_transcript}</p>
                <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-slate-500 pt-1 border-t border-[#E2E8F0]">
                  <span>{g.primary_department_name} · {g.district} ({g.ward})</span>
                  <span className="tabular-nums">SLA: {formatDate(g.sla_due_at)}</span>
                </div>
              </Link>
            ))}
          </div>
        )}

        {/* Pagination */}
        <div className="flex items-center justify-between pt-4 mt-4 border-t border-[#E2E8F0] text-[13px] text-slate-600">
          <span className="tabular-nums">
            Showing {items.length} of {total} complaint(s) · Page {page} of {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="inline-flex items-center gap-1 px-3 h-8 rounded-[6px] border border-[#E2E8F0] disabled:opacity-40">
              <ChevronLeft className="w-4 h-4" /> Prev
            </button>
            <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="inline-flex items-center gap-1 px-3 h-8 rounded-[6px] border border-[#E2E8F0] disabled:opacity-40">
              Next <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
