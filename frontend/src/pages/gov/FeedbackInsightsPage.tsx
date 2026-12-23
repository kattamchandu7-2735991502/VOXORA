import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Megaphone } from 'lucide-react';
import { apiFetch } from '../../api';
import { formatDateTime, LoadingSkeleton, useToast } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { INDIAN_STATES } from '../../types';

export const FeedbackInsightsPage: React.FC = () => {
  const { user } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'super_admin' || user?.role === 'dept_admin';

  const [fb, setFb] = useState<any>(null);
  const [demo, setDemo] = useState<any>(null);
  const [anns, setAnns] = useState<any[]>([]);

  const [annTitle, setAnnTitle] = useState('');
  const [annMsg, setAnnMsg] = useState('');
  const [annType, setAnnType] = useState<'UPDATE' | 'MAINTENANCE' | 'ALERT' | 'PUBLIC_ISSUE'>('UPDATE');
  const [annState, setAnnState] = useState('');

  const load = () => {
    apiFetch('/api/analytics/feedback-insights').then(setFb).catch(() => null);
    apiFetch('/api/analytics/demographics').then(setDemo).catch(() => null);
    apiFetch<any[]>(isAdmin ? '/api/admin/announcements' : '/api/public/announcements').then(setAnns).catch(() => []);
  };

  useEffect(load, [isAdmin]);

  const sendAnnouncement = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiFetch<any>('/api/admin/announcements', {
        method: 'POST',
        body: JSON.stringify({
          title: annTitle.trim(),
          message: annMsg.trim(),
          announcement_type: annType,
          target_state: annState,
        }),
      });
      setAnnTitle('');
      setAnnMsg('');
      toast.push(`Sent in-app to ${res.recipients_notified} citizen(s).`, 'success');
      load();
    } catch (err: any) {
      toast.push(err.message, 'error');
    }
  };

  if (!fb || !demo) return <LoadingSkeleton rows={6} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-[28px] font-semibold text-[#0B1F3A]">Feedback, Public Opinion & Announcements</h1>
        <p className="text-[14px] text-slate-600 mt-0.5">
          DB-computed citizen satisfaction, reopened cases, aggregated participation insights, and citizen notices.
        </p>
      </div>

      {/* Feedback Summary */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Total Feedback', value: fb.total_feedback },
          { label: 'Avg Satisfaction', value: fb.avg_rating ? `${fb.avg_rating} / 5` : '—' },
          { label: 'Reopened Cases', value: fb.reopened_count },
          { label: 'Registered Citizens', value: demo.registered_citizens },
        ].map((k) => (
          <div key={k.label} className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
            <div className="text-[28px] font-semibold text-[#0B1F3A] tabular-nums">{k.value}</div>
            <div className="text-[13px] text-slate-500 mt-1">{k.label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A] mb-3">Satisfaction Rating Distribution</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={fb.rating_distribution}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                <XAxis dataKey="stars" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#15803D" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A] mb-3">Complaint Submission Methods (Non-PII)</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={demo.submission_methods}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                <XAxis dataKey="method" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#1D4ED8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Top Repeated Problem Localities</h2>
          <div className="divide-y divide-[#E2E8F0] text-[13px]">
            {fb.top_repeated_localities.map((l: any, i: number) => (
              <div key={i} className="py-2.5 flex justify-between gap-2">
                <span className="text-[#0B1F3A] font-medium">{l.ward}, {l.district}</span>
                <span className="tabular-nums text-slate-600">{l.count} complaint(s)</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Language & Participation Insights</h2>
          <div className="flex flex-wrap gap-2">
            {demo.language_breakdown.map((l: any) => (
              <span key={l.language} className="px-3 py-1 rounded-full bg-[#F8FAFC] border border-[#E2E8F0] text-[13px] tabular-nums">
                {l.language}: <strong>{l.count}</strong>
              </span>
            ))}
          </div>
          <p className="text-[12px] text-slate-500 pt-2">{demo.privacy_notice}</p>
        </div>
      </div>

      {/* Citizen Announcements */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Megaphone className="w-5 h-5 text-[#EA580C]" />
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Citizen Communication & Announcements</h2>
        </div>

        {isAdmin && (
          <form onSubmit={sendAnnouncement} className="space-y-3 bg-[#F8FAFC] border border-[#E2E8F0] rounded-[10px] p-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <input required placeholder="Announcement title..." value={annTitle} onChange={(e) => setAnnTitle(e.target.value)} className="sm:col-span-2 h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]" />
              <select value={annType} onChange={(e) => setAnnType(e.target.value as any)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
                <option value="UPDATE">General Update</option>
                <option value="MAINTENANCE">Planned Maintenance</option>
                <option value="ALERT">Service Alert</option>
                <option value="PUBLIC_ISSUE">Public Issue Notice</option>
              </select>
            </div>
            <textarea required rows={2} placeholder="Message delivered in-app to matching citizens (no external SMS/email sent unless configured)..." value={annMsg} onChange={(e) => setAnnMsg(e.target.value)} className="w-full p-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]" />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <select value={annState} onChange={(e) => setAnnState(e.target.value)} className="h-9 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
                <option value="">All States</option>
                {INDIAN_STATES.map((s) => <option key={s}>{s}</option>)}
              </select>
              <button type="submit" className="px-4 h-9 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium">
                Send In-App Announcement
              </button>
            </div>
          </form>
        )}

        <div className="divide-y divide-[#E2E8F0]">
          {anns.length === 0 ? (
            <p className="text-[13px] text-slate-500 py-2">No announcements published yet.</p>
          ) : (
            anns.map((a) => (
              <div key={a.id} className="py-3 space-y-1">
                <div className="flex flex-wrap justify-between gap-2 text-[13px]">
                  <span className="font-semibold text-[#0B1F3A]">[{a.announcement_type}] {a.title}</span>
                  <span className="text-[12px] text-slate-500 tabular-nums">{formatDateTime(a.created_at)}</span>
                </div>
                <p className="text-[13px] text-slate-600">{a.message}</p>
                {a.recipients_notified !== undefined && (
                  <p className="text-[12px] text-slate-400">Notified in-app: {a.recipients_notified} citizen(s)</p>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
