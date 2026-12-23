import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiFetch } from '../../api';
import { MapView } from '../../components/MapView';
import { LoadingSkeleton } from '../../components/ui';
import { INDIAN_STATES } from '../../types';

export const AnalyticsMapPage: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [stateFilter, setStateFilter] = useState('');

  useEffect(() => {
    const qs = stateFilter ? `?state=${encodeURIComponent(stateFilter)}` : '';
    apiFetch(`/api/analytics/overview${qs}`).then(setData).catch(() => null);
  }, [stateFilter]);

  if (!data) return <LoadingSkeleton rows={6} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-semibold text-[#0B1F3A]">Analytics & Hotspot Map</h1>
          <p className="text-[14px] text-slate-600">SQL-computed governance insights, SLA trends, and geospatial clusters.</p>
        </div>
        <select value={stateFilter} onChange={(e) => setStateFilter(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px]">
          <option value="">All States</option>
          {INDIAN_STATES.map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Total Cases', value: data.kpis.total },
          { label: 'Resolution Rate', value: `${data.kpis.resolution_rate_pct}%` },
          { label: 'Overdue SLA', value: data.kpis.overdue },
          { label: 'Avg Rating', value: data.kpis.avg_rating ? `${data.kpis.avg_rating} / 5` : '—' },
        ].map((k) => (
          <div key={k.label} className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
            <div className="text-[28px] font-semibold text-[#0B1F3A] tabular-nums">{k.value}</div>
            <div className="text-[13px] text-slate-500 mt-1">{k.label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A] mb-3">Avg Resolution vs SLA Target (Hours)</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_department.slice(0, 8)} margin={{ bottom: 36 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                <XAxis dataKey="department" tick={{ fontSize: 11 }} angle={-22} textAnchor="end" interval={0} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="avg_resolution_hours" name="Avg Resolution (h)" fill="#1D4ED8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="target_sla_hours" name="Target SLA (h)" fill="#94A3B8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A] mb-3">Monthly Trend</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.monthly_trend}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Line type="monotone" dataKey="submitted" stroke="#1D4ED8" strokeWidth={2} />
                <Line type="monotone" dataKey="resolved" stroke="#15803D" strokeWidth={2} />
                <Line type="monotone" dataKey="pending" stroke="#EA580C" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">SQL-Computed Governance Insights</h2>
          {data.governance_insights.map((ins: any, i: number) => (
            <div key={i} className="rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
              <div className="text-[14px] font-medium text-[#0B1F3A]">{ins.title}</div>
              <div className="text-[13px] text-slate-600 mt-0.5">{ins.detail}</div>
            </div>
          ))}
        </div>
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Backlog Forecasts</h2>
            <span className="text-[12px] px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-800 border border-orange-200">
              {data.forecast_badge}
            </span>
          </div>
          {data.backlog_forecast.map((f: any) => (
            <div key={f.horizon} className="flex items-center justify-between rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
              <div>
                <div className="text-[14px] font-medium text-[#0B1F3A]">{f.horizon}</div>
                <div className="text-[12px] text-slate-500">{f.method}</div>
              </div>
              <div className="text-[20px] font-semibold text-[#0B1F3A] tabular-nums">{f.projected_open}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
        <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Geospatial Case Map</h2>
        <MapView
          center={[19.0, 78.5]}
          zoom={5}
          height={360}
          points={data.map_points.map((p: any) => ({
            lat: p.lat,
            lng: p.lng,
            label: `${p.tracking_id} (${p.status})`,
            sublabel: `${p.department} · ${p.title}`,
            color: p.status === 'RESOLVED' ? '#15803D' : p.status === 'ESCALATED' ? '#DC2626' : '#1D4ED8',
          }))}
        />
      </div>
    </div>
  );
};
