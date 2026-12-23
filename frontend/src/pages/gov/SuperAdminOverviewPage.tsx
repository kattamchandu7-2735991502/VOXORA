import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Plus, RefreshCw, Search, UserCheck, UserX } from 'lucide-react';
import { apiFetch } from '../../api';
import { LoadingSkeleton, useToast } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useRealtimeUpdates } from '../../hooks/useRealtimeUpdates';

interface DeptRow {
  id: number;
  name: string;
  slug: string;
  code: string;
  officers: number;
  admins: number;
  disabled: number;
  open: number;
  urgent: number;
  resolved: number;
}

interface OverviewRes {
  totals: {
    departments: number;
    officers: number;
    dept_admins: number;
    super_admins: number;
    disabled_accounts: number;
    open_complaints: number;
    resolved_complaints: number;
  };
  departments: DeptRow[];
}

interface StaffUser {
  id: number;
  officer_id: string | null;
  full_name: string;
  email: string;
  role: string;
  department_id: number | null;
  department_name: string | null;
  is_active: boolean;
}

export const SuperAdminOverviewPage: React.FC = () => {
  const { user } = useAuth();
  const toast = useToast();

  const [overview, setOverview] = useState<OverviewRes | null>(null);
  const [users, setUsers] = useState<StaffUser[]>([]);
  const [tab, setTab] = useState<'departments' | 'accounts'>('departments');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);

  const [showCreate, setShowCreate] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [officerId, setOfficerId] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<'officer' | 'dept_admin'>('officer');
  const [deptId, setDeptId] = useState<number>(1);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const [ov, us] = await Promise.all([
        apiFetch<OverviewRes>('/api/admin/departments-overview'),
        apiFetch<StaffUser[]>('/api/admin/users'),
      ]);
      setOverview(ov);
      setUsers(us.filter((u) => u.role !== 'citizen'));
      if (ov.departments.length > 0 && !ov.departments.some((d) => d.id === deptId)) {
        setDeptId(ov.departments[0].id);
      }
    } catch (e: any) {
      if (!silent) toast.push(e.message || 'Could not load Super Admin overview.', 'error');
    } finally {
      if (!silent) setLoading(false);
    }
  }, [deptId]);

  useEffect(() => {
    load();
  }, [load]);

  const isLive = useRealtimeUpdates(() => load(true));

  const toggleStatus = async (u: StaffUser) => {
    try {
      await apiFetch(`/api/admin/users/${u.id}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: !u.is_active }),
      });
      toast.push(`${u.officer_id || u.email} ${!u.is_active ? 'enabled' : 'disabled'}.`, 'success');
      await load();
    } catch (e: any) {
      toast.push(e.message || 'Failed to update status.', 'error');
    }
  };

  const createStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await apiFetch<{ officer_id: string }>('/api/admin/users', {
        method: 'POST',
        body: JSON.stringify({
          full_name: fullName,
          email,
          officer_id: officerId.trim() || undefined,
          password,
          role,
          department_id: deptId,
        }),
      });
      toast.push(`Account created: ${res.officer_id}`, 'success');
      setFullName('');
      setEmail('');
      setOfficerId('');
      setPassword('');
      setShowCreate(false);
      await load();
    } catch (err: any) {
      toast.push(err.message || 'Creation failed.', 'error');
    } finally {
      setBusy(false);
    }
  };

  if (loading && !overview) return <LoadingSkeleton rows={5} />;
  if (!overview) return null;

  const filteredUsers = users.filter((u) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      (u.officer_id || '').toLowerCase().includes(q) ||
      u.full_name.toLowerCase().includes(q) ||
      (u.department_name || '').toLowerCase().includes(q) ||
      u.role.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="text-[12px] px-2.5 py-0.5 rounded-full bg-[#0F172A] text-white font-medium">
              Super Admin
            </span>
            {user?.officer_id && (
              <span className="text-[12px] font-mono text-slate-500">{user.officer_id}</span>
            )}
          </div>
          <h1 className="font-display text-[30px] font-bold tracking-tight text-[#0B1F3A]">
            System Control
          </h1>
          <p className="text-[13px] text-slate-500">All 13 departments, officer accounts & system analytics</p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/gov/analytics"
            className="inline-flex items-center gap-1.5 px-3.5 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A] hover:border-[#0B1F3A]"
          >
            Analytics
          </Link>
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
            className="inline-flex items-center gap-1.5 px-3.5 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A] hover:border-[#0B1F3A]"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {/* 4 Counters */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4">
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#0B1F3A] tabular-nums">{overview.totals.departments}</div>
          <div className="text-[12px] text-slate-500">Departments</div>
        </div>
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#1D4ED8] tabular-nums">{overview.totals.officers}</div>
          <div className="text-[12px] text-slate-500">Officers</div>
        </div>
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#0B1F3A] tabular-nums">{overview.totals.dept_admins}</div>
          <div className="text-[12px] text-slate-500">Dept Admins</div>
        </div>
        <div className="rounded-[12px] bg-white border border-[#E2E8F0] px-5 py-4">
          <div className="text-[28px] font-semibold text-[#EA580C] tabular-nums">{overview.totals.open_complaints}</div>
          <div className="text-[12px] text-slate-500">Open Cases</div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex gap-1 p-1 rounded-[10px] bg-white border border-[#E2E8F0]">
          <button
            onClick={() => setTab('departments')}
            className={`px-4 h-9 rounded-[7px] text-[13px] font-medium transition ${
              tab === 'departments' ? 'bg-[#0F172A] text-white' : 'text-slate-600 hover:text-[#0B1F3A]'
            }`}
          >
            Departments ({overview.departments.length})
          </button>
          <button
            onClick={() => setTab('accounts')}
            className={`px-4 h-9 rounded-[7px] text-[13px] font-medium transition ${
              tab === 'accounts' ? 'bg-[#0F172A] text-white' : 'text-slate-600 hover:text-[#0B1F3A]'
            }`}
          >
            Accounts ({users.length})
          </button>
        </div>

        {tab === 'accounts' && (
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                placeholder="Search ID, name, dept..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="h-9 pl-9 pr-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] w-52"
              />
            </div>
            <button
              onClick={() => setShowCreate(!showCreate)}
              className="inline-flex items-center gap-1.5 px-3.5 h-9 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium hover:bg-blue-800"
            >
              <Plus className="w-4 h-4" /> New Account
            </button>
          </div>
        )}
      </div>

      {tab === 'departments' && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {overview.departments.map((d) => (
            <Link
              key={d.id}
              to={`/gov/dept/${d.slug}`}
              className="group rounded-[12px] bg-white border border-[#E2E8F0] p-5 hover:border-[#0B1F3A] transition space-y-3"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded bg-[#0F172A] text-white">
                  {d.code}
                </span>
                <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-[#0B1F3A] group-hover:translate-x-0.5 transition" />
              </div>
              <div className="text-[16px] font-semibold text-[#0B1F3A]">{d.name}</div>
              <div className="flex items-center gap-4 text-[12px] text-slate-600 tabular-nums">
                <span>{d.officers} Officers</span>
                <span>{d.admins} Admin</span>
                <span className="text-[#EA580C] font-medium">{d.open} Open</span>
                <span className="text-[#15803D] font-medium">{d.resolved} Solved</span>
              </div>
            </Link>
          ))}
        </div>
      )}

      {tab === 'accounts' && (
        <div className="space-y-4">
          {showCreate && (
            <form
              onSubmit={createStaff}
              className="rounded-[12px] bg-white border border-[#E2E8F0] p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3"
            >
              <input required placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
              <input required type="email" placeholder="Official Email" value={email} onChange={(e) => setEmail(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
              <input placeholder="Officer ID (optional auto)" value={officerId} onChange={(e) => setOfficerId(e.target.value.toUpperCase())} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px] font-mono uppercase" />
              <input required type="password" minLength={8} placeholder="Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
              <select value={role} onChange={(e) => setRole(e.target.value as 'officer' | 'dept_admin')} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
                <option value="officer">Officer</option>
                <option value="dept_admin">Department Admin</option>
              </select>
              <select value={deptId} onChange={(e) => setDeptId(Number(e.target.value))} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
                {overview.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
              <button disabled={busy} type="submit" className="h-10 rounded-[8px] bg-[#0F172A] text-white text-[13px] font-medium hover:bg-slate-800 sm:col-span-2 lg:col-span-3">
                {busy ? 'Creating...' : 'Create Staff Account'}
              </button>
            </form>
          )}

          <div className="rounded-[12px] bg-white border border-[#E2E8F0] overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="bg-[#F8FAFC] border-b border-[#E2E8F0] text-[12px] text-slate-500">
                <tr>
                  <th className="py-3 px-4 font-medium">Officer ID</th>
                  <th className="py-3 px-4 font-medium">Name</th>
                  <th className="py-3 px-4 font-medium">Department</th>
                  <th className="py-3 px-4 font-medium">Role</th>
                  <th className="py-3 px-4 font-medium">Status</th>
                  <th className="py-3 px-4 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {filteredUsers.map((u) => (
                  <tr key={u.id} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-4 font-mono font-medium text-[#0B1F3A]">{u.officer_id || '—'}</td>
                    <td className="py-3 px-4 text-[#0B1F3A]">{u.full_name}</td>
                    <td className="py-3 px-4 text-slate-600">{u.department_name || 'All'}</td>
                    <td className="py-3 px-4 capitalize text-slate-600">{u.role.replace('_', ' ')}</td>
                    <td className="py-3 px-4">
                      <span
                        className={`text-[11px] font-medium px-2 py-0.5 rounded-full border ${
                          u.is_active
                            ? 'bg-emerald-50 text-[#15803D] border-emerald-200'
                            : 'bg-red-50 text-[#DC2626] border-red-200'
                        }`}
                      >
                        {u.is_active ? 'Active' : 'Disabled'}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right">
                      {u.id !== user?.id && (
                        <button
                          onClick={() => toggleStatus(u)}
                          className="inline-flex items-center gap-1 px-2.5 h-8 rounded-[6px] border border-[#E2E8F0] text-[12px] font-medium text-[#0B1F3A] hover:border-[#0B1F3A]"
                        >
                          {u.is_active ? <UserX className="w-3.5 h-3.5" /> : <UserCheck className="w-3.5 h-3.5" />}
                          {u.is_active ? 'Disable' : 'Enable'}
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
