import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Construction, Droplets, FilePlus2, Megaphone, Search, Trash2, Zap } from 'lucide-react';
import { apiFetch } from '../../api';
import { EmptyState, formatDate, LoadingSkeleton, StatusBadge } from '../../components/ui';
import { useLang } from '../../context/LangContext';
import { useRealtimeUpdates } from '../../hooks/useRealtimeUpdates';
import type { GrievanceSummary } from '../../types';

export const CitizenDashboard: React.FC = () => {
  const { t } = useLang();
  const [items, setItems] = useState<GrievanceSummary[]>([]);
  const [announcements, setAnnouncements] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const load = useCallback((silent = false) => {
    Promise.all([
      apiFetch<{ items: GrievanceSummary[] }>('/api/grievances?limit=100'),
      apiFetch<any[]>('/api/public/announcements').catch(() => []),
    ])
      .then(([g, a]) => {
        setItems(g.items);
        setAnnouncements(a);
      })
      .finally(() => {
        if (!silent) setLoading(false);
      });
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useRealtimeUpdates(() => load(true));

  const filtered = items.filter((g) => {
    const matchStatus = !statusFilter || g.status === statusFilter;
    const term = search.trim().toLowerCase();
    const matchSearch =
      !term ||
      g.tracking_id.toLowerCase().includes(term) ||
      g.title.toLowerCase().includes(term) ||
      g.primary_department_name.toLowerCase().includes(term);
    return matchStatus && matchSearch;
  });

  const counts = {
    total: items.length,
    pending: items.filter((i) => ['SUBMITTED', 'AI_ANALYZED', 'ASSIGNED', 'NEEDS_INFO'].includes(i.status)).length,
    inProgress: items.filter((i) => i.status === 'IN_PROGRESS' || i.status === 'REOPENED').length,
    resolved: items.filter((i) => i.status === 'RESOLVED').length,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold text-[#0B1F3A]">{t('myGrievances')}</h1>
          <p className="text-[14px] text-slate-600">{t('myGrievancesDesc')}</p>
        </div>
        <Link
          to="/citizen/submit"
          className="inline-flex items-center gap-2 px-5 h-11 rounded-[8px] bg-[#1D4ED8] text-white text-[14px] font-medium hover:bg-blue-800"
        >
          <FilePlus2 className="w-4 h-4" /> {t('submitGrievance')}
        </Link>
      </div>

      {/* 4 Clean KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: t('totalFiled'), value: counts.total },
          { label: t('pendingAction'), value: counts.pending },
          { label: t('inProgress'), value: counts.inProgress },
          { label: t('resolved'), value: counts.resolved },
        ].map((k) => (
          <div key={k.label} className="rounded-[12px] border border-[#E2E8F0] bg-white p-5">
            <div className="text-[26px] font-semibold text-[#0B1F3A] tabular-nums">{k.value}</div>
            <div className="text-[13px] text-slate-500 mt-0.5">{k.label}</div>
          </div>
        ))}
      </div>

      {announcements.length > 0 && (
        <div className="rounded-[10px] border border-orange-200 bg-orange-50/70 px-4 py-3 text-[13px] text-orange-900 flex items-start gap-2.5">
          <Megaphone className="w-4 h-4 text-[#EA580C] shrink-0 mt-0.5" />
          <div>
            <strong>{announcements[0].title}:</strong> {announcements[0].message}
          </div>
        </div>
      )}

      {/* Simple Complaints List */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-5 space-y-4">
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search ID, title, or department..."
              className="w-full h-10 pl-9 pr-3 rounded-[8px] border border-[#E2E8F0] text-[14px]"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px]"
          >
            <option value="">All Statuses</option>
            <option value="SUBMITTED">Submitted</option>
            <option value="ASSIGNED">Assigned</option>
            <option value="IN_PROGRESS">In Progress</option>
            <option value="NEEDS_INFO">Needs Info</option>
            <option value="ESCALATED">Escalated</option>
            <option value="RESOLVED">Resolved</option>
          </select>
        </div>

        {loading ? (
          <LoadingSkeleton rows={4} />
        ) : filtered.length === 0 ? (
          <EmptyState
            title="No complaints yet"
            action={
              <Link to="/citizen/submit" className="px-4 py-2 rounded-[8px] bg-[#1D4ED8] text-white text-[14px] font-medium">
                {t('submitGrievance')}
              </Link>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[14px]">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[12px] text-slate-500 uppercase">
                  <th className="py-3 pr-4 font-medium">ID</th>
                  <th className="py-3 pr-4 font-medium">Problem</th>
                  <th className="py-3 pr-4 font-medium">Department(s)</th>
                  <th className="py-3 pr-4 font-medium">Status</th>
                  <th className="py-3 font-medium">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {filtered.map((g) => (
                  <tr key={g.id} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 pr-4 whitespace-nowrap">
                      <Link to={`/citizen/grievances/${g.id}`} className="font-medium text-[#1D4ED8] hover:underline tabular-nums">
                        {g.tracking_id}
                      </Link>
                    </td>
                    <td className="py-3 pr-4 max-w-xs truncate text-[#0B1F3A]">
                      {g.title}
                    </td>
                    <td className="py-3 pr-4 text-slate-600">
                      <span>{g.primary_department_name}</span>
                      {g.is_multi_dept && (
                        <span className="ml-2 text-[11px] font-medium px-2 py-0.5 rounded-full bg-blue-50 text-blue-800 whitespace-nowrap">
                          {g.subtask_depts && g.subtask_depts.length > 1
                            ? `${g.subtask_depts.length} Depts`
                            : 'Multi-Dept'}
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-4"><StatusBadge status={g.status} /></td>
                    <td className="py-3 text-slate-500 whitespace-nowrap tabular-nums">{formatDate(g.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
