import React, { useState } from 'react';
import { Search, ShieldCheck } from 'lucide-react';
import { apiFetch } from '../api';
import { PublicFooter, PublicNavbar } from '../components/Layout';
import { StatusTimeline } from '../components/StatusTimeline';
import { formatDateTime, PriorityBadge, StatusBadge } from '../components/ui';

export const TrackPage: React.FC = () => {
  const [tid, setTid] = useState('VXR-2026-TS-WTR-0001');
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const lookup = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!tid.trim()) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch(`/api/public/track/${encodeURIComponent(tid.trim())}`);
      setData(res);
    } catch (err: any) {
      setData(null);
      setError(err.message || 'Tracking ID not found.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F8FAFC]">
      <PublicNavbar />
      <main className="flex-1 max-w-3xl mx-auto w-full px-4 sm:px-6 py-12 space-y-6">
        <div>
          <h1 className="text-[28px] font-semibold text-[#0B1F3A]">Track a Grievance</h1>
          <p className="text-[14px] text-slate-600 mt-1">
            Enter your VOXORA tracking ID to view live progress. Strictly zero personal data is shown.
          </p>
        </div>

        <form onSubmit={lookup} className="flex flex-col sm:flex-row gap-3">
          <input
            value={tid}
            onChange={(e) => setTid(e.target.value)}
            placeholder="e.g., VXR-2026-TS-WTR-0001"
            className="flex-1 h-11 px-4 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px] tabular-nums"
          />
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center justify-center gap-2 px-5 h-11 rounded-[8px] bg-[#1D4ED8] text-white text-[14px] font-medium hover:bg-blue-800 disabled:opacity-50"
          >
            <Search className="w-4 h-4" /> {busy ? 'Checking...' : 'Track'}
          </button>
        </form>

        {error && (
          <div className="rounded-[8px] border border-red-200 bg-red-50 text-red-900 px-4 py-3 text-[14px]">
            {error}
          </div>
        )}

        {data && (
          <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="text-[12px] font-medium text-slate-500 uppercase">Tracking ID</div>
                <div className="text-[20px] font-semibold text-[#0B1F3A] tabular-nums">{data.tracking_id}</div>
                <div className="text-[13px] text-slate-600 mt-0.5">
                  {data.primary_department} · {data.district}, {data.state}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <PriorityBadge priority={data.priority} />
                <StatusBadge status={data.status} />
              </div>
            </div>

            <StatusTimeline status={data.status} />

            {data.subtasks?.length > 0 && (
              <div className="space-y-2.5 pt-4 border-t border-[#E2E8F0]">
                <h2 className="text-[15px] font-semibold text-[#0B1F3A]">Multi-Department Progress</h2>
                {data.subtasks.map((s: any) => (
                  <div key={s.step_order} className="flex flex-wrap items-center justify-between gap-2 bg-[#F8FAFC] rounded-[8px] px-4 py-3">
                    <div className="text-[14px] text-[#0B1F3A]">
                      <strong className="tabular-nums">Step {s.step_order}:</strong> {s.department_name}
                      {s.is_conditional && <span className="text-[12px] text-slate-500 ml-2">(Conditional)</span>}
                    </div>
                    <StatusBadge status={s.status} />
                  </div>
                ))}
              </div>
            )}

            <div className="flex items-start gap-2 text-[12px] text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-[8px] px-3 py-2.5">
              <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{data.privacy_notice}</span>
            </div>

            <div className="text-[12px] text-slate-500 tabular-nums">
              Created: {formatDateTime(data.created_at)} · Last Updated: {formatDateTime(data.updated_at)}
            </div>
          </div>
        )}
      </main>
      <PublicFooter />
    </div>
  );
};
