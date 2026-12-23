import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiFetch } from '../api';
import { PublicFooter, PublicNavbar } from '../components/Layout';
import { MapView } from '../components/MapView';
import { LoadingSkeleton } from '../components/ui';

export const TransparencyPage: React.FC = () => {
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    apiFetch('/api/public/transparency').then(setData).catch(() => null);
  }, []);

  return (
    <div className="min-h-screen flex flex-col bg-[#F8FAFC]">
      <PublicNavbar />
      <main className="flex-1 max-w-7xl mx-auto w-full px-4 sm:px-6 py-10 space-y-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-[28px] font-semibold text-[#0B1F3A]">Public Transparency Dashboard</h1>
            <p className="text-[14px] text-slate-600 mt-1">
              Strictly anonymized civic performance metrics aggregated at ward (~1 km grid) level.
            </p>
          </div>
          <span className="text-[12px] px-3 py-1 rounded-full bg-orange-50 text-orange-800 border border-orange-200">
            {data?.data_label || 'Synthetic Demo Data (Anonymized)'}
          </span>
        </div>

        {!data ? (
          <LoadingSkeleton rows={5} />
        ) : (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {[
                { label: 'Total Complaints', value: data.kpis.total },
                { label: 'Resolved Rate', value: `${data.kpis.resolution_rate_pct}%` },
                { label: 'Avg Resolution Time', value: `${data.kpis.avg_resolution_hours}h` },
                { label: 'Multi-Dept Cases', value: data.kpis.multi_dept_cases },
              ].map((k) => (
                <div key={k.label} className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
                  <div className="text-[28px] font-semibold text-[#0B1F3A] tabular-nums">{k.value}</div>
                  <div className="text-[13px] text-slate-500 mt-1">{k.label}</div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
                <h2 className="text-[16px] font-semibold text-[#0B1F3A] mb-4">Resolution Volume by Department</h2>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.by_department.slice(0, 8)} margin={{ bottom: 36 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                      <XAxis dataKey="department" tick={{ fontSize: 11 }} angle={-22} textAnchor="end" interval={0} />
                      <YAxis tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Bar dataKey="resolved" name="Resolved" fill="#15803D" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="pending" name="Pending" fill="#EA580C" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6">
                <h2 className="text-[16px] font-semibold text-[#0B1F3A] mb-4">Monthly Submitted vs Resolved</h2>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.monthly_trend}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                      <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                      <YAxis tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Line type="monotone" dataKey="submitted" stroke="#1D4ED8" strokeWidth={2} />
                      <Line type="monotone" dataKey="resolved" stroke="#15803D" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
              <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Aggregated Hotspot Map (Zero PII)</h2>
              <MapView
                center={[19.0, 78.5]}
                zoom={5}
                height={340}
                points={data.hotspots.map((h: any) => ({
                  lat: h.lat,
                  lng: h.lng,
                  count: h.count,
                  label: `${h.district}, ${h.state}`,
                  sublabel: `${h.count} complaints · ${h.resolved} resolved`,
                  color: h.count >= 5 ? '#EA580C' : '#1D4ED8',
                }))}
              />
            </div>
          </>
        )}
      </main>
      <PublicFooter />
    </div>
  );
};
