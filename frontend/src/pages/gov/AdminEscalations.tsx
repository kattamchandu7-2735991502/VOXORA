import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { apiFetch } from '../../api';
import { formatDateTime, StatusBadge, useToast } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';

export const AdminEscalations: React.FC = () => {
  const { user } = useAuth();
  const toast = useToast();
  const isSuper = user?.role === 'super_admin';

  const [tab, setTab] = useState<'escalations' | 'portals' | 'groups' | 'departments' | 'sla' | 'ai' | 'duplicates' | 'audit'>('escalations');
  const [escalations, setEscalations] = useState<any[]>([]);
  const [integrations, setIntegrations] = useState<any[]>([]);
  const [intLogs, setIntLogs] = useState<any[]>([]);
  const [groups, setGroups] = useState<any[]>([]);
  const [depts, setDepts] = useState<any[]>([]);
  const [slas, setSlas] = useState<any[]>([]);
  const [aiAcc, setAiAcc] = useState<any>(null);
  const [dups, setDups] = useState<any[]>([]);
  const [audits, setAudits] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);

  const [newDeptName, setNewDeptName] = useState('');
  const [newDeptCode, setNewDeptCode] = useState('');
  const [newDeptSla, setNewDeptSla] = useState(72);

  const loadAll = () => {
    apiFetch<any[]>('/api/admin/escalations').then(setEscalations).catch(() => []);
    apiFetch<any[]>('/api/admin/integrations').then(setIntegrations).catch(() => []);
    apiFetch<any[]>('/api/admin/integrations/logs').then(setIntLogs).catch(() => []);
    apiFetch<any[]>('/api/admin/groups').then(setGroups).catch(() => []);
    apiFetch<any[]>('/api/admin/departments').then(setDepts).catch(() => []);
    apiFetch<any[]>('/api/admin/sla-policies').then(setSlas).catch(() => []);
    apiFetch<any[]>('/api/admin/duplicates').then(setDups).catch(() => []);
    if (isSuper) {
      apiFetch('/api/admin/ai-accuracy').then(setAiAcc).catch(() => null);
      apiFetch<any[]>('/api/admin/audit-logs').then(setAudits).catch(() => []);
    }
  };

  useEffect(loadAll, [isSuper]);

  const runSweep = async () => {
    setBusy(true);
    try {
      const res = await apiFetch<any>('/api/admin/escalations/sweep', { method: 'POST' });
      toast.push(`Sweep done: ${res.escalations_created} escalation(s) created.`, 'success');
      loadAll();
    } catch (e: any) {
      toast.push(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const detectGroups = async () => {
    const res = await apiFetch<any>('/api/admin/groups/detect', { method: 'POST' });
    toast.push(`Grouped issues updated (${res.groups_created} new, ${res.groups_updated} updated).`, 'success');
    loadAll();
  };

  const addDepartment = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/api/admin/departments', {
        method: 'POST',
        body: JSON.stringify({ name: newDeptName.trim(), code: newDeptCode.trim().toUpperCase(), default_sla_hours: newDeptSla }),
      });
      setNewDeptName('');
      setNewDeptCode('');
      toast.push('Department added dynamically.', 'success');
      loadAll();
    } catch (err: any) {
      toast.push(err.message, 'error');
    }
  };

  const retryLog = async (id: number) => {
    await apiFetch(`/api/admin/integrations/logs/${id}/retry`, { method: 'POST' });
    toast.push('Integration handoff retried safely.', 'info');
    loadAll();
  };

  const reviewDup = async (id: number, status: 'CONFIRMED' | 'DISMISSED') => {
    await apiFetch(`/api/admin/duplicates/${id}/review`, {
      method: 'POST',
      body: JSON.stringify({ status }),
    });
    toast.push(`Duplicate marked ${status}`, 'success');
    loadAll();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold text-[#0B1F3A]">
            {isSuper ? 'Admin, Portals & Escalations' : 'Portals, SLA & Escalations'}
          </h1>
          <p className="text-[14px] text-slate-600">External government handoffs, smart complaint groups, departments, SLAs, AI accuracy, and audit logs.</p>
        </div>
        {isSuper && (
          <button
            disabled={busy}
            onClick={runSweep}
            className="inline-flex items-center gap-2 px-4 h-10 rounded-[8px] bg-[#EA580C] text-white text-[14px] font-medium hover:bg-orange-700 disabled:opacity-50"
          >
            <RefreshCw className="w-4 h-4" /> {busy ? 'Running...' : 'Run Escalation Sweep Now'}
          </button>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { k: 'escalations', l: `Escalations (${escalations.length})` },
          { k: 'portals', l: `External Portals (${integrations.length})` },
          { k: 'groups', l: `Complaint Groups (${groups.length})` },
          ...(isSuper ? [{ k: 'departments', l: `Departments (${depts.length})` }] : []),
          { k: 'sla', l: 'SLA Policies' },
          { k: 'duplicates', l: `Duplicates (${dups.length})` },
          ...(isSuper ? [{ k: 'ai', l: 'AI Accuracy' }, { k: 'audit', l: 'Audit Logs' }] : []),
        ].map((t) => (
          <button
            key={t.k}
            onClick={() => setTab(t.k as any)}
            className={`px-3.5 h-9 rounded-[8px] text-[13px] font-medium border ${
              tab === t.k ? 'bg-[#0B1F3A] text-white border-[#0B1F3A]' : 'bg-white text-slate-700 border-[#E2E8F0]'
            }`}
          >
            {t.l}
          </button>
        ))}
      </div>

      {tab === 'escalations' && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 overflow-x-auto">
          {escalations.length === 0 ? (
            <p className="text-[14px] text-slate-500">No escalations yet. Click "Run Escalation Sweep Now" to scan overdue cases.</p>
          ) : (
            <table className="w-full text-left text-[13px] border-collapse">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[12px] text-slate-500 uppercase">
                  <th className="py-2.5 pr-4">Tracking ID</th>
                  <th className="py-2.5 pr-4">Department</th>
                  <th className="py-2.5 pr-4">Level</th>
                  <th className="py-2.5 pr-4">Reason</th>
                  <th className="py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {escalations.map((e) => (
                  <tr key={e.id}>
                    <td className="py-3 pr-4 font-medium tabular-nums">{e.tracking_id}</td>
                    <td className="py-3 pr-4">{e.department_name}</td>
                    <td className="py-3 pr-4 font-semibold text-[#DC2626]">L{e.level}</td>
                    <td className="py-3 pr-4 text-slate-600">{e.reason}</td>
                    <td className="py-3"><StatusBadge status={e.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === 'portals' && (
        <div className="space-y-4">
          <div className="rounded-[12px] border border-orange-200 bg-orange-50 px-4 py-3 text-[13px] text-orange-900">
            <strong>Honest Integration Notice:</strong> No live external government APIs or credentials are configured. Configured portals operate in <strong>HANDOFF_ONLY</strong> mode, creating official cross-portal reference logs without inventing API calls.
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {integrations.map((p) => (
              <div key={p.id} className="rounded-[12px] border border-[#E2E8F0] bg-white p-5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-[15px] font-semibold text-[#0B1F3A]">{p.name}</div>
                  <StatusBadge status={p.status} />
                </div>
                <div className="text-[12px] text-slate-500">{p.domain} · {p.department_name} · Auth: {p.auth_configured ? 'Configured' : 'Not Configured'}</div>
                <p className="text-[13px] text-slate-600">{p.notes}</p>
                <div className="text-[12px] text-slate-500 tabular-nums">Handoff Logs: {p.log_count} · Failed: {p.fail_count}</div>
              </div>
            ))}
          </div>
          <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 overflow-x-auto space-y-3">
            <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Integration & Handoff Logs</h2>
            <table className="w-full text-left text-[13px] border-collapse">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[12px] text-slate-500 uppercase">
                  <th className="py-2 pr-3">Tracking / Task</th>
                  <th className="py-2 pr-3">Portal</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Attempts</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {intLogs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2.5 pr-3 tabular-nums font-medium">{l.tracking_id} {l.task_code && <span className="text-[#1D4ED8]">({l.task_code})</span>}</td>
                    <td className="py-2.5 pr-3">{l.integration_name}</td>
                    <td className="py-2.5 pr-3"><StatusBadge status={l.status} /></td>
                    <td className="py-2.5 pr-3 tabular-nums">{l.attempt_count}</td>
                    <td className="py-2.5">
                      {isSuper && (
                        <button onClick={() => retryLog(l.id)} className="text-[12px] text-[#1D4ED8] hover:underline">Retry Sync</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'groups' && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Smart Locality Complaint Groups</h2>
              <p className="text-[13px] text-slate-600">Groups recurring complaints in the same ward & category while preserving every citizen’s individual ID.</p>
            </div>
            <button onClick={detectGroups} className="px-4 h-9 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium">
              Run Grouping Scan
            </button>
          </div>
          <div className="space-y-2.5">
            {groups.length === 0 ? (
              <p className="text-[13px] text-slate-500">No recurring clusters detected yet.</p>
            ) : (
              groups.map((grp) => (
                <div key={grp.id} className="rounded-[10px] border border-[#E2E8F0] bg-[#F8FAFC] p-4 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-[14px] font-semibold text-[#0B1F3A]">
                      <span className="text-[#1D4ED8] tabular-nums mr-2">{grp.group_code}</span>{grp.title}
                    </div>
                    <div className="text-[12px] text-slate-600">{grp.department_name} · {grp.ward}, {grp.district}, {grp.state}</div>
                  </div>
                  <span className="text-[13px] font-semibold px-3 py-1 rounded-full bg-blue-50 text-[#1D4ED8] border border-blue-200 tabular-nums">
                    {grp.complaint_count} related complaints
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === 'departments' && isSuper && (
        <div className="space-y-4">
          <form onSubmit={addDepartment} className="rounded-[12px] border border-[#E2E8F0] bg-white p-5 flex flex-wrap gap-3 items-end">
            <input required placeholder="New Department Name" value={newDeptName} onChange={(e) => setNewDeptName(e.target.value)} className="flex-1 min-w-[200px] h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
            <input required placeholder="Code (e.g. TRF)" maxLength={5} value={newDeptCode} onChange={(e) => setNewDeptCode(e.target.value)} className="w-32 h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
            <input type="number" min={4} max={720} value={newDeptSla} onChange={(e) => setNewDeptSla(Number(e.target.value))} className="w-28 h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" aria-label="Base SLA hours" />
            <button type="submit" className="px-4 h-10 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium">Add Department</button>
          </form>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {depts.map((d) => (
              <div key={d.id} className="rounded-[10px] border border-[#E2E8F0] bg-white p-4">
                <div className="font-semibold text-[#0B1F3A] text-[14px]">{d.name} <span className="text-[12px] text-slate-400">({d.code})</span></div>
                <div className="text-[12px] text-slate-500 mt-1 tabular-nums">Default SLA: {d.default_sla_hours}h</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'sla' && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 overflow-x-auto">
          <table className="w-full text-left text-[13px] border-collapse">
            <thead>
              <tr className="border-b border-[#E2E8F0] text-[12px] text-slate-500 uppercase">
                <th className="py-2.5 pr-4">Department</th>
                <th className="py-2.5 pr-4">Priority</th>
                <th className="py-2.5 pr-4">Response (h)</th>
                <th className="py-2.5">Resolution (h)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {slas.map((s) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-4 font-medium text-[#0B1F3A]">{s.department_name}</td>
                  <td className="py-2.5 pr-4">{s.priority}</td>
                  <td className="py-2.5 pr-4 tabular-nums">{s.response_hours}h</td>
                  <td className="py-2.5 tabular-nums">{s.resolution_hours}h</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'duplicates' && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          {dups.map((d) => (
            <div key={d.id} className="rounded-[10px] border border-[#E2E8F0] bg-[#F8FAFC] p-4 flex flex-wrap items-center justify-between gap-3 text-[13px]">
              <div>
                <div className="font-medium text-[#0B1F3A]">
                  <span className="tabular-nums">{d.tracking_id}</span> ↔ <span className="tabular-nums">{d.matched_tracking_id}</span>
                  <span className="ml-2 text-orange-800 font-semibold tabular-nums">{d.similarity_pct}%</span>
                </div>
                <div className="text-slate-600 mt-0.5">{d.reason}</div>
              </div>
              <div className="flex items-center gap-2">
                {d.reviewed_status === 'PENDING' ? (
                  <>
                    <button onClick={() => reviewDup(d.id, 'CONFIRMED')} className="px-3 h-8 rounded-[6px] bg-[#15803D] text-white text-[12px]">Confirm</button>
                    <button onClick={() => reviewDup(d.id, 'DISMISSED')} className="px-3 h-8 rounded-[6px] border border-[#E2E8F0] bg-white text-[12px]">Dismiss</button>
                  </>
                ) : (
                  <StatusBadge status={d.reviewed_status} />
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'ai' && aiAcc && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-[#F8FAFC] rounded-[10px] p-4"><div className="text-[24px] font-semibold tabular-nums">{aiAcc.accuracy_pct}%</div><div className="text-[12px] text-slate-500">AI vs Human Match</div></div>
            <div className="bg-[#F8FAFC] rounded-[10px] p-4"><div className="text-[24px] font-semibold tabular-nums">{aiAcc.total_reviewed}</div><div className="text-[12px] text-slate-500">Reviewed Analyses</div></div>
            <div className="bg-[#F8FAFC] rounded-[10px] p-4"><div className="text-[24px] font-semibold tabular-nums">{aiAcc.recent_overrides.length}</div><div className="text-[12px] text-slate-500">Human Overrides</div></div>
          </div>
        </div>
      )}

      {tab === 'audit' && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 overflow-x-auto">
          <table className="w-full text-left text-[13px] border-collapse">
            <thead>
              <tr className="border-b border-[#E2E8F0] text-[12px] text-slate-500 uppercase">
                <th className="py-2.5 pr-4">Time</th>
                <th className="py-2.5 pr-4">Action</th>
                <th className="py-2.5 pr-4">Actor (Masked)</th>
                <th className="py-2.5">Role</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {audits.slice(0, 60).map((a) => (
                <tr key={a.id}>
                  <td className="py-2.5 pr-4 whitespace-nowrap tabular-nums text-slate-500">{formatDateTime(a.created_at)}</td>
                  <td className="py-2.5 pr-4 font-medium text-[#0B1F3A]">{a.action}</td>
                  <td className="py-2.5 pr-4 text-slate-600">{a.actor_label}</td>
                  <td className="py-2.5 text-slate-500">{a.actor_role}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
