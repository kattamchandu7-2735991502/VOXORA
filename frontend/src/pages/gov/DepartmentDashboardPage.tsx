import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowRight, Check, Plus, RefreshCw, ShieldAlert, UserCheck, UserX, X } from 'lucide-react';
import { ApiError, apiFetch } from '../../api';
import { EmptyState, LoadingSkeleton, PriorityBadge, StatusBadge, useToast } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useRealtimeUpdates } from '../../hooks/useRealtimeUpdates';

interface DeptComplaint {
  id: number;
  tracking_id: string;
  title: string;
  primary_department_name: string;
  district: string;
  ward: string;
  priority: string;
  status: string;
  is_overdue: boolean;
  is_multi_dept: boolean;
  assigned_officer_id: number | null;
  assigned_officer_name: string;
  assigned_officer_code: string | null;
  subtask_depts: string[];
  urgency_rank: number | null;
}

interface DeptOfficer {
  id: number;
  officer_id: string | null;
  full_name: string;
  role: string;
  ward: string;
  district: string;
  is_active: boolean;
  active_load: number;
}

interface DeptDashboardData {
  department: { id: number; name: string; slug: string; code: string; description: string; default_sla_hours: number };
  viewer_role: string;
  stats: { open: number; urgent: number; resolved: number; total: number; officers: number };
  complaints: DeptComplaint[];
  officers: DeptOfficer[];
}

export const DepartmentDashboardPage: React.FC = () => {
  const { deptSlug } = useParams<{ deptSlug: string }>();
  const { user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [data, setData] = useState<DeptDashboardData | null>(null);
  const [tab, setTab] = useState<'complaints' | 'officers'>('complaints');
  const [showSolved, setShowSolved] = useState(false);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  // Add Officer form (Dept Admin / Super Admin)
  const [showAdd, setShowAdd] = useState(false);
  const [newName, setNewName] = useState('');
  const [newOfficerId, setNewOfficerId] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [newWard, setNewWard] = useState('');
  const [creating, setCreating] = useState(false);

  const canManageOfficers = user?.role === 'dept_admin' || user?.role === 'super_admin';

  const load = useCallback(async (silent = false) => {
    if (!deptSlug) return;
    if (!silent) setLoading(true);
    setForbidden(null);
    try {
      const res = await apiFetch<DeptDashboardData>(
        `/api/departments/${deptSlug}/dashboard?include_resolved=${showSolved}`
      );
      setData(res);
    } catch (e: any) {
      if (e instanceof ApiError && e.status === 403) {
        setForbidden(e.message || 'You are not authorized to access this department.');
      } else if (!silent) {
        toast.push(e.message || 'Failed to load department dashboard.', 'error');
      }
    } finally {
      if (!silent) setLoading(false);
    }
  }, [deptSlug, showSolved]);

  useEffect(() => {
    load();
  }, [load]);

  const isLive = useRealtimeUpdates(() => load(true));

  const updateStatus = async (item: DeptComplaint, status: 'IN_PROGRESS' | 'RESOLVED') => {
    setBusyId(item.id);
    try {
      await apiFetch(`/api/grievances/${item.id}/status`, {
        method: 'POST',
        body: JSON.stringify({
          status,
          note:
            status === 'RESOLVED'
              ? `Solved by ${user?.full_name || 'Officer'} (${user?.officer_id || ''}).`
              : 'Not solved yet — work in progress.',
        }),
      });
      toast.push(
        status === 'RESOLVED'
          ? `${item.tracking_id} Solved · Citizen notified`
          : `${item.tracking_id} Marked Not Solved`,
        'success'
      );
      await load();
    } catch (e: any) {
      toast.push(e.message || 'Complete open sub-tasks first.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const toggleOfficerActive = async (off: DeptOfficer) => {
    if (!deptSlug) return;
    try {
      await apiFetch(`/api/departments/${deptSlug}/officers/${off.id}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: !off.is_active }),
      });
      toast.push(`${off.officer_id || off.full_name} ${!off.is_active ? 'enabled' : 'disabled'}.`, 'success');
      await load();
    } catch (e: any) {
      toast.push(e.message || 'Could not update account status.', 'error');
    }
  };

  const createOfficer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!deptSlug) return;
    setCreating(true);
    try {
      const res = await apiFetch<{ officer_id: string }>(`/api/departments/${deptSlug}/officers`, {
        method: 'POST',
        body: JSON.stringify({
          full_name: newName,
          officer_id: newOfficerId.trim() || undefined,
          password: newPassword,
          ward: newWard,
        }),
      });
      toast.push(`Officer created: ${res.officer_id}`, 'success');
      setNewName('');
      setNewOfficerId('');
      setNewPassword('');
      setNewWard('');
      setShowAdd(false);
      await load();
    } catch (err: any) {
      toast.push(err.message || 'Could not create officer.', 'error');
    } finally {
      setCreating(false);
    }
  };

  if (forbidden) {
    const home =
      user?.role === 'super_admin'
        ? '/gov/admin'
        : user?.department_slug
        ? `/gov/dept/${user.department_slug}`
        : '/gov';
    return (
      <div className="max-w-lg mx-auto mt-12 rounded-[12px] border border-red-200 bg-white p-8 text-center space-y-4">
        <div className="w-12 h-12 rounded-full bg-red-50 text-[#DC2626] flex items-center justify-center mx-auto">
          <ShieldAlert className="w-6 h-6" />
        </div>
        <h1 className="text-[20px] font-semibold text-[#0B1F3A]">Unauthorized Department Access</h1>
        <p className="text-[14px] text-slate-600">{forbidden}</p>
        <button
          onClick={() => navigate(home)}
          className="inline-flex items-center gap-1.5 px-4 h-10 rounded-[8px] bg-[#0F172A] text-white text-[14px] font-medium hover:bg-slate-800"
        >
          Go to My Department <ArrowRight className="w-4 h-4" />
        </button>
      </div>
    );
  }

  if (loading && !data) return <LoadingSkeleton rows={5} />;
  if (!data) return null;

  const roleLabel =
    user?.role === 'super_admin'
      ? 'Super Admin'
      : user?.role === 'dept_admin'
      ? 'Department Admin'
      : 'Officer';

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded bg-[#0F172A] text-white">
              {data.department.code}
            </span>
            <span className="text-[12px] px-2.5 py-0.5 rounded-full bg-blue-50 text-[#1D4ED8] border border-blue-200 font-medium">
              {roleLabel}
            </span>
            {user?.officer_id && (
              <span className="text-[12px] font-mono text-slate-500">{user.officer_id}</span>
            )}
          </div>
          <h1 className="font-display text-[28px] sm:text-[32px] font-bold tracking-tight text-[#0B1F3A]">
            {data.department.name}
          </h1>
          <p className="text-[13px] text-slate-500">
            {user?.role === 'officer'
              ? 'Complaints assigned to you · Ranked by urgency'
              : 'All departmental complaints & officers'}
          </p>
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

      {/* Minimal Counters */}
      <div className={`grid gap-3 sm:gap-4 ${canManageOfficers ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-3'}`}>
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#0B1F3A] tabular-nums">{data.stats.open}</div>
          <div className="text-[12px] text-slate-500">Open</div>
        </div>
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#DC2626] tabular-nums">{data.stats.urgent}</div>
          <div className="text-[12px] text-slate-500">Urgent</div>
        </div>
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#15803D] tabular-nums">{data.stats.resolved}</div>
          <div className="text-[12px] text-slate-500">Solved</div>
        </div>
        {canManageOfficers && (
          <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
            <div className="text-[28px] font-semibold text-[#1D4ED8] tabular-nums">{data.stats.officers}</div>
            <div className="text-[12px] text-slate-500">Officers</div>
          </div>
        )}
      </div>

      {/* Role-scoped Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex gap-1 p-1 rounded-[10px] bg-white border border-[#E2E8F0]">
          <button
            onClick={() => setTab('complaints')}
            className={`px-4 h-9 rounded-[7px] text-[13px] font-medium transition ${
              tab === 'complaints' ? 'bg-[#0F172A] text-white' : 'text-slate-600 hover:text-[#0B1F3A]'
            }`}
          >
            Complaints
          </button>
          {canManageOfficers && (
            <button
              onClick={() => setTab('officers')}
              className={`px-4 h-9 rounded-[7px] text-[13px] font-medium transition ${
                tab === 'officers' ? 'bg-[#0F172A] text-white' : 'text-slate-600 hover:text-[#0B1F3A]'
              }`}
            >
              Officers ({data.officers.length})
            </button>
          )}
        </div>

        {tab === 'complaints' && (
          <label className="inline-flex items-center gap-2 text-[13px] text-slate-600 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={showSolved}
              onChange={(e) => setShowSolved(e.target.checked)}
              className="rounded border-slate-300"
            />
            Show Solved
          </label>
        )}

        {tab === 'officers' && canManageOfficers && (
          <button
            onClick={() => setShowAdd(!showAdd)}
            className="inline-flex items-center gap-1.5 px-3.5 h-9 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium hover:bg-blue-800"
          >
            <Plus className="w-4 h-4" /> Add Officer
          </button>
        )}
      </div>

      {/* Complaints List */}
      {tab === 'complaints' && (
        <div className="space-y-3">
          {data.complaints.length === 0 ? (
            <EmptyState
              title="No complaints in this view"
              description={showSolved ? 'No records found.' : 'All assigned complaints are resolved.'}
            />
          ) : (
            data.complaints.map((item) => {
              const isResolved = item.status === 'RESOLVED';
              return (
                <div
                  key={item.id}
                  className="rounded-[12px] bg-white border border-[#E2E8F0] p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:border-slate-300 transition"
                >
                  <div className="flex items-start gap-3.5 min-w-0 flex-1">
                    <div
                      className={`w-9 h-9 rounded-[8px] flex items-center justify-center text-[13px] font-semibold tabular-nums shrink-0 ${
                        isResolved
                          ? 'bg-emerald-50 text-[#15803D]'
                          : item.priority === 'CRITICAL'
                          ? 'bg-red-50 text-[#DC2626]'
                          : 'bg-[#F1F5F9] text-[#0B1F3A]'
                      }`}
                    >
                      {item.urgency_rank ? `#${item.urgency_rank}` : <Check className="w-4 h-4" />}
                    </div>
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[12px] font-mono text-slate-500">{item.tracking_id}</span>
                        <PriorityBadge priority={item.priority} />
                        <StatusBadge status={item.status} />
                        {item.is_overdue && (
                          <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-red-50 text-[#DC2626] border border-red-200">
                            Overdue
                          </span>
                        )}
                      </div>
                      <div className="text-[15px] font-medium text-[#0B1F3A] truncate">{item.title}</div>
                      <div className="text-[12px] text-slate-500">
                        {item.ward ? `${item.ward}, ` : ''}
                        {item.district}
                        {canManageOfficers && item.assigned_officer_code && (
                          <> · Assigned: <span className="font-mono">{item.assigned_officer_code}</span> ({item.assigned_officer_name})</>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {!isResolved && (
                      <button
                        disabled={busyId === item.id}
                        onClick={() => updateStatus(item, 'IN_PROGRESS')}
                        className="inline-flex items-center gap-1 px-3 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[12px] font-medium text-slate-700 hover:border-orange-400 hover:text-orange-800 disabled:opacity-50"
                      >
                        <X className="w-3.5 h-3.5" /> Not Solved
                      </button>
                    )}
                    {!isResolved && (
                      <button
                        disabled={busyId === item.id}
                        onClick={() => updateStatus(item, 'RESOLVED')}
                        className="inline-flex items-center gap-1 px-3 h-9 rounded-[8px] bg-[#15803D] text-white text-[12px] font-medium hover:bg-emerald-800 disabled:opacity-50"
                      >
                        <Check className="w-3.5 h-3.5" /> Solved
                      </button>
                    )}
                    <Link
                      to={`/gov/grievances/${item.id}`}
                      className="inline-flex items-center justify-center w-9 h-9 rounded-[8px] border border-[#E2E8F0] text-[#0B1F3A] hover:border-[#0B1F3A] transition"
                      aria-label="Open complaint"
                    >
                      <ArrowRight className="w-4 h-4" />
                    </Link>
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {/* Officers Management (Dept Admin & Super Admin) */}
      {tab === 'officers' && canManageOfficers && (
        <div className="space-y-4">
          {showAdd && (
            <form
              onSubmit={createOfficer}
              className="rounded-[12px] bg-white border border-[#E2E8F0] p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3"
            >
              <input
                required
                placeholder="Officer Full Name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]"
              />
              <input
                placeholder={`Officer ID (auto e.g. ${data.department.code}-OFF-04)`}
                value={newOfficerId}
                onChange={(e) => setNewOfficerId(e.target.value.toUpperCase())}
                className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px] font-mono uppercase"
              />
              <input
                required
                type="password"
                minLength={8}
                placeholder="Password (min 8 chars)"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]"
              />
              <input
                placeholder="Ward / Zone"
                value={newWard}
                onChange={(e) => setNewWard(e.target.value)}
                className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]"
              />
              <button
                disabled={creating}
                type="submit"
                className="h-10 rounded-[8px] bg-[#0F172A] text-white text-[13px] font-medium hover:bg-slate-800 disabled:opacity-50"
              >
                {creating ? 'Creating...' : 'Create Officer'}
              </button>
            </form>
          )}

          <div className="rounded-[12px] bg-white border border-[#E2E8F0] overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="bg-[#F8FAFC] border-b border-[#E2E8F0] text-[12px] text-slate-500">
                <tr>
                  <th className="py-3 px-4 font-medium">Officer ID</th>
                  <th className="py-3 px-4 font-medium">Name</th>
                  <th className="py-3 px-4 font-medium">Role</th>
                  <th className="py-3 px-4 font-medium">Ward</th>
                  <th className="py-3 px-4 font-medium">Load</th>
                  <th className="py-3 px-4 font-medium">Status</th>
                  <th className="py-3 px-4 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {data.officers.map((off) => (
                  <tr key={off.id} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-4 font-mono text-[#0B1F3A] font-medium">{off.officer_id || '—'}</td>
                    <td className="py-3 px-4 text-[#0B1F3A]">{off.full_name}</td>
                    <td className="py-3 px-4 capitalize text-slate-600">{off.role.replace('_', ' ')}</td>
                    <td className="py-3 px-4 text-slate-600">{off.ward || off.district}</td>
                    <td className="py-3 px-4 tabular-nums text-[#0B1F3A]">{off.active_load}</td>
                    <td className="py-3 px-4">
                      <span
                        className={`text-[11px] font-medium px-2 py-0.5 rounded-full border ${
                          off.is_active
                            ? 'bg-emerald-50 text-[#15803D] border-emerald-200'
                            : 'bg-red-50 text-[#DC2626] border-red-200'
                        }`}
                      >
                        {off.is_active ? 'Active' : 'Disabled'}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right">
                      {off.role === 'officer' && (
                        <button
                          onClick={() => toggleOfficerActive(off)}
                          className="inline-flex items-center gap-1 px-2.5 h-8 rounded-[6px] border border-[#E2E8F0] text-[12px] font-medium text-[#0B1F3A] hover:border-[#0B1F3A]"
                        >
                          {off.is_active ? <UserX className="w-3.5 h-3.5" /> : <UserCheck className="w-3.5 h-3.5" />}
                          {off.is_active ? 'Disable' : 'Enable'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
