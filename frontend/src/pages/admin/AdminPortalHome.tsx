import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  BarChart3,
  Bell,
  Building2,
  ClipboardList,
  Globe,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { apiFetch } from '../../api';
import { LoadingSkeleton, useToast } from '../../components/ui';

export const AdminPortalHome: React.FC = () => {
  const toast = useToast();
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [deptCount, setDeptCount] = useState(13);
  const [portalCount, setPortalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [sweeping, setSweeping] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [g, d, p] = await Promise.all([
        apiFetch<{ counts: Record<string, number> }>('/api/grievances?limit=1'),
        apiFetch<any[]>('/api/admin/departments'),
        apiFetch<any[]>('/api/admin/integrations'),
      ]);
      setCounts(g.counts || {});
      setDeptCount(d.length);
      setPortalCount(p.length);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const runSweep = async () => {
    setSweeping(true);
    try {
      const res = await apiFetch<any>('/api/admin/escalations/sweep', { method: 'POST' });
      toast.push(`Sweep done: ${res.escalations_created} escalation(s) created.`, 'success');
      load();
    } catch (e: any) {
      toast.push(e.message, 'error');
    } finally {
      setSweeping(false);
    }
  };

  if (loading) return <LoadingSkeleton rows={4} />;

  const cards = [
    { title: 'All Citizen Complaints', metric: `${counts.all ?? 0}`, desc: 'Search, filter & reassign every complaint.', to: '/admin/complaints', icon: ClipboardList },
    { title: 'Departments & SLA Rules', metric: `${deptCount}`, desc: 'Add departments & manage deadlines.', to: '/admin/manage', icon: Building2 },
    { title: 'External Gov Portals', metric: `${portalCount}`, desc: 'Monitor portal handoffs & retries.', to: '/admin/manage', icon: Globe },
    { title: 'Escalations & Audit Logs', metric: `${counts.overdue ?? 0} overdue`, desc: 'Review delays, AI accuracy & logs.', to: '/admin/manage', icon: ShieldAlert },
    { title: 'Analytics & Map', metric: 'Charts', desc: 'Department trends & hotspot map.', to: '/gov/analytics', icon: BarChart3 },
    { title: 'Feedback & Notices', metric: 'Citizens', desc: 'Ratings, opinion & announcements.', to: '/gov/insights', icon: Bell },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold text-[#0B1F3A]">Administrator Portal</h1>
          <p className="text-[14px] text-slate-600">Simple control hub for all complaints, departments, and public updates.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={runSweep}
            disabled={sweeping}
            className="inline-flex items-center gap-1.5 px-4 h-10 rounded-[8px] border border-[#EA580C] text-[#EA580C] bg-white text-[13px] font-medium disabled:opacity-50"
          >
            <RefreshCw className="w-4 h-4" /> {sweeping ? 'Scanning...' : 'Escalation Sweep'}
          </button>
          <Link
            to="/admin/complaints"
            className="inline-flex items-center gap-1.5 px-4 h-10 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium hover:bg-blue-800"
          >
            All Complaints <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Total Complaints', value: counts.all ?? 0 },
          { label: 'Pending', value: counts.pending_ack ?? 0 },
          { label: 'In Progress', value: counts.in_progress ?? 0 },
          { label: 'Resolved', value: counts.completed ?? 0 },
        ].map((k) => (
          <div key={k.label} className="rounded-[12px] border border-[#E2E8F0] bg-white p-5">
            <div className="text-[26px] font-semibold text-[#0B1F3A] tabular-nums">{k.value}</div>
            <div className="text-[13px] text-slate-500 mt-0.5">{k.label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <Link
              key={c.title}
              to={c.to}
              className="group rounded-[12px] border border-[#E2E8F0] bg-white p-5 hover:border-[#1D4ED8] transition space-y-2"
            >
              <div className="flex items-center justify-between">
                <Icon className="w-5 h-5 text-[#1D4ED8]" strokeWidth={1.75} />
                <span className="text-[12px] font-medium text-slate-500 tabular-nums">{c.metric}</span>
              </div>
              <div className="text-[15px] font-semibold text-[#0B1F3A] group-hover:text-[#1D4ED8]">{c.title}</div>
              <div className="text-[13px] text-slate-600">{c.desc}</div>
            </Link>
          );
        })}
      </div>
    </div>
  );
};
