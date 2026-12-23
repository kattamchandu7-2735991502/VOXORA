import React, { useState } from 'react';
import { Check, CheckCircle2, Clock, Lock, Play, ShieldAlert, Trash2 } from 'lucide-react';
import type { Subtask, UserRole } from '../types';
import { formatDateTime, StatusBadge } from './ui';

interface SubtaskChainProps {
  subtasks: Subtask[];
  viewerRole?: UserRole;
  viewerDeptId?: number | null;
  viewerId?: number | null;
  onAcknowledge?: (id: number) => Promise<void>;
  onAccept?: (id: number) => Promise<void>;
  onStart?: (id: number) => Promise<void>;
  onComplete?: (id: number, notes: string, condAnswer?: 'YES' | 'NO') => Promise<void>;
  onWaive?: (id: number, reason: string) => Promise<void>;
  onDeadline?: (id: number, slaDueAt: string, reason: string) => Promise<void>;
  onRemove?: (id: number, reason: string) => Promise<void>;
}

export const SubtaskChain: React.FC<SubtaskChainProps> = ({
  subtasks,
  viewerRole,
  viewerDeptId,
  viewerId,
  onAcknowledge,
  onAccept,
  onStart,
  onComplete,
  onWaive,
  onDeadline,
  onRemove,
}) => {
  const [notesMap, setNotesMap] = useState<Record<number, string>>({});
  const [condMap, setCondMap] = useState<Record<number, 'YES' | 'NO'>>({});
  const [waiveId, setWaiveId] = useState<number | null>(null);
  const [waiveReason, setWaiveReason] = useState('');
  const [deadlineId, setDeadlineId] = useState<number | null>(null);
  const [deadlineVal, setDeadlineVal] = useState('');
  const [deadlineReason, setDeadlineReason] = useState('');
  const [removeId, setRemoveId] = useState<number | null>(null);
  const [removeReason, setRemoveReason] = useState('');
  const [busyId, setBusyId] = useState<number | null>(null);

  if (!subtasks.length) return null;

  const isCitizenOrPublic = !viewerRole || viewerRole === 'citizen';

  return (
    <div className="space-y-3">
      {subtasks.map((st) => {
        const condChild = subtasks.find((c) => c.depends_on_subtask_id === st.id && c.is_conditional);
        const canAct =
          !isCitizenOrPublic &&
          (viewerRole === 'super_admin' ||
            (viewerRole === 'dept_admin' && viewerDeptId === st.department_id) ||
            (viewerRole === 'officer' && viewerId === st.assigned_officer_id));
        const isAdmin =
          viewerRole === 'super_admin' || (viewerRole === 'dept_admin' && viewerDeptId === st.department_id);
        const canWaive =
          isAdmin && ['BLOCKED_BY_DEPENDENCY', 'PENDING', 'IN_PROGRESS', 'ESCALATED'].includes(st.status);

        return (
          <div key={st.id} className="rounded-[10px] border border-[#E2E8F0] bg-[#F8FAFC] p-4 flex flex-col gap-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="space-y-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[12px] font-semibold px-2 py-0.5 rounded-full bg-[#0B1F3A] text-white tabular-nums">
                    Step {st.step_order}
                  </span>
                  {st.task_code && (
                    <span className="text-[12px] font-semibold px-2 py-0.5 rounded bg-white border border-[#E2E8F0] text-[#1D4ED8] tabular-nums">
                      {st.task_code}
                    </span>
                  )}
                  <span className="text-[15px] font-semibold text-[#0B1F3A]">{st.department_name}</span>
                  {st.is_primary && (
                    <span className="text-[12px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-800 border border-blue-200">
                      Lead Nodal
                    </span>
                  )}
                  {st.is_conditional && (
                    <span className="text-[12px] px-2 py-0.5 rounded-full bg-orange-50 text-orange-800 border border-orange-200">
                      Conditional
                    </span>
                  )}
                </div>
                <p className="text-[14px] text-slate-700 font-medium">{st.title}</p>
                {!isCitizenOrPublic && (
                  <p className="text-[12px] text-slate-500">
                    Assigned: {st.assigned_officer_name || 'Unassigned'}
                    {st.sla_due_at ? ` · Deadline: ${formatDateTime(st.sla_due_at)}` : ''}
                    {st.acknowledged_at ? ' · Ack ✓' : ''}
                    {st.accepted_at ? ' · Accepted ✓' : ''}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {st.is_overdue && (
                  <span className="inline-flex items-center gap-1 text-[12px] text-[#DC2626] font-medium">
                    <Clock className="w-3.5 h-3.5" /> Overdue
                  </span>
                )}
                <StatusBadge status={st.status} />
              </div>
            </div>

            {st.status === 'BLOCKED_BY_DEPENDENCY' && (
              <div className="flex items-center gap-2 text-[12px] text-slate-600">
                <Lock className="w-3.5 h-3.5 shrink-0" />
                <span>Waiting for prerequisite step to complete.</span>
              </div>
            )}

            {st.completion_notes && (
              <div className="text-[13px] text-emerald-900 bg-emerald-50 border border-emerald-200 rounded-[8px] px-3 py-2">
                {st.condition_answer && <strong>Condition ({st.condition_answer}) · </strong>}
                {st.completion_notes}
              </div>
            )}

            {st.waive_reason && (
              <div className="text-[13px] text-slate-700 bg-slate-100 rounded-[8px] px-3 py-2">
                <strong>Waived:</strong> {st.waive_reason}
              </div>
            )}

            {/* Quick Acknowledge / Accept / Start row */}
            {canAct && !['COMPLETED', 'WAIVED', 'NOT_REQUIRED'].includes(st.status) && (
              <div className="flex flex-wrap gap-2">
                {!st.acknowledged_at && onAcknowledge && (
                  <button
                    disabled={busyId === st.id}
                    onClick={async () => {
                      setBusyId(st.id);
                      try { await onAcknowledge(st.id); } finally { setBusyId(null); }
                    }}
                    className="inline-flex items-center gap-1 px-3 h-8 rounded-[6px] border border-[#E2E8F0] bg-white text-[12px] font-medium text-[#0B1F3A]"
                  >
                    <Check className="w-3.5 h-3.5" /> Acknowledge Task
                  </button>
                )}
                {!st.accepted_at && st.status !== 'BLOCKED_BY_DEPENDENCY' && onAccept && (
                  <button
                    disabled={busyId === st.id}
                    onClick={async () => {
                      setBusyId(st.id);
                      try { await onAccept(st.id); } finally { setBusyId(null); }
                    }}
                    className="inline-flex items-center gap-1 px-3 h-8 rounded-[6px] bg-[#0B1F3A] text-white text-[12px] font-medium"
                  >
                    <Check className="w-3.5 h-3.5" /> Accept Task
                  </button>
                )}
                {st.status === 'PENDING' && onStart && (
                  <button
                    disabled={busyId === st.id}
                    onClick={async () => {
                      setBusyId(st.id);
                      try { await onStart(st.id); } finally { setBusyId(null); }
                    }}
                    className="inline-flex items-center gap-1.5 px-3 h-8 rounded-[6px] bg-[#1D4ED8] text-white text-[12px] font-medium hover:bg-blue-800 disabled:opacity-50"
                  >
                    <Play className="w-3 h-3" /> Start Step {st.step_order}
                  </button>
                )}
              </div>
            )}

            {canAct && (st.status === 'IN_PROGRESS' || st.status === 'ESCALATED' || st.status === 'PENDING') && onComplete && (
              <div className="pt-2 border-t border-[#E2E8F0] space-y-2.5">
                {condChild && (
                  <div className="space-y-1.5">
                    <label className="block text-[13px] font-medium text-[#0B1F3A]">
                      {condChild.condition_question} (Required to unlock/skip Step {condChild.step_order})
                    </label>
                    <div className="flex flex-wrap items-center gap-2">
                      {(['YES', 'NO'] as const).map((ans) => (
                        <button
                          key={ans}
                          type="button"
                          onClick={() => setCondMap((p) => ({ ...p, [st.id]: ans }))}
                          className={`px-4 h-9 rounded-[8px] text-[13px] font-medium border ${
                            condMap[st.id] === ans ? 'bg-[#0B1F3A] text-white border-[#0B1F3A]' : 'bg-white text-slate-700 border-[#E2E8F0]'
                          }`}
                        >
                          {ans === 'YES' ? 'Yes — Unlock Step ' + condChild.step_order : 'No — Not Required'}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="text"
                    placeholder="Completion notes (departmental work done)..."
                    value={notesMap[st.id] || ''}
                    onChange={(e) => setNotesMap((p) => ({ ...p, [st.id]: e.target.value }))}
                    className="flex-1 h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]"
                  />
                  <button
                    disabled={busyId === st.id || (Boolean(condChild) && !condMap[st.id])}
                    onClick={async () => {
                      setBusyId(st.id);
                      try { await onComplete(st.id, notesMap[st.id] || '', condMap[st.id]); } finally { setBusyId(null); }
                    }}
                    className="inline-flex items-center justify-center gap-1.5 px-4 h-10 rounded-[8px] bg-[#15803D] text-white text-[13px] font-medium hover:bg-emerald-800 disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-4 h-4" /> Mark Task Completed
                  </button>
                </div>
              </div>
            )}

            {/* Admin Controls */}
            {isAdmin && (
              <div className="flex flex-wrap gap-3 pt-1">
                {canWaive && onWaive && waiveId !== st.id && (
                  <button onClick={() => setWaiveId(st.id)} className="inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-[#EA580C]">
                    <ShieldAlert className="w-3.5 h-3.5" /> Waive (with reason)
                  </button>
                )}
                {onDeadline && deadlineId !== st.id && (
                  <button onClick={() => setDeadlineId(st.id)} className="inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-[#1D4ED8]">
                    <Clock className="w-3.5 h-3.5" /> Change Deadline
                  </button>
                )}
                {viewerRole === 'super_admin' && !st.is_primary && onRemove && removeId !== st.id && (
                  <button onClick={() => setRemoveId(st.id)} className="inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-[#DC2626]">
                    <Trash2 className="w-3.5 h-3.5" /> Remove Incorrect Dept
                  </button>
                )}
              </div>
            )}

            {waiveId === st.id && onWaive && (
              <div className="flex flex-col sm:flex-row gap-2">
                <input value={waiveReason} onChange={(e) => setWaiveReason(e.target.value)} placeholder="Mandatory waive reason..." className="flex-1 h-9 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]" />
                <button disabled={waiveReason.trim().length < 5} onClick={async () => { await onWaive(st.id, waiveReason.trim()); setWaiveId(null); setWaiveReason(''); }} className="px-3 h-9 rounded-[8px] bg-[#EA580C] text-white text-[12px] font-medium disabled:opacity-50">Confirm Waive</button>
                <button onClick={() => setWaiveId(null)} className="px-3 h-9 rounded-[8px] border border-[#E2E8F0] text-[12px]">Cancel</button>
              </div>
            )}

            {deadlineId === st.id && onDeadline && (
              <div className="flex flex-col sm:flex-row gap-2">
                <input type="datetime-local" value={deadlineVal} onChange={(e) => setDeadlineVal(e.target.value)} className="h-9 px-2.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[12px]" />
                <input value={deadlineReason} onChange={(e) => setDeadlineReason(e.target.value)} placeholder="Reason for policy change..." className="flex-1 h-9 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[12px]" />
                <button disabled={!deadlineVal || deadlineReason.trim().length < 5} onClick={async () => { await onDeadline(st.id, new Date(deadlineVal).toISOString(), deadlineReason.trim()); setDeadlineId(null); setDeadlineVal(''); setDeadlineReason(''); }} className="px-3 h-9 rounded-[8px] bg-[#1D4ED8] text-white text-[12px] font-medium disabled:opacity-50">Save</button>
                <button onClick={() => setDeadlineId(null)} className="px-3 h-9 rounded-[8px] border border-[#E2E8F0] text-[12px]">Cancel</button>
              </div>
            )}

            {removeId === st.id && onRemove && (
              <div className="flex flex-col sm:flex-row gap-2">
                <input value={removeReason} onChange={(e) => setRemoveReason(e.target.value)} placeholder="Audit reason to remove assignment..." className="flex-1 h-9 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[12px]" />
                <button disabled={removeReason.trim().length < 5} onClick={async () => { await onRemove(st.id, removeReason.trim()); setRemoveId(null); setRemoveReason(''); }} className="px-3 h-9 rounded-[8px] bg-[#DC2626] text-white text-[12px] font-medium disabled:opacity-50">Confirm Remove</button>
                <button onClick={() => setRemoveId(null)} className="px-3 h-9 rounded-[8px] border border-[#E2E8F0] text-[12px]">Cancel</button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};
