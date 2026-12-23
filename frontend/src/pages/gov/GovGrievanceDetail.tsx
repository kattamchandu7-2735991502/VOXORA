import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Download,
  GitMerge,
  Printer,
  RefreshCw,
  Send,
  UploadCloud,
} from 'lucide-react';
import { apiFetch, apiUrl, downloadProtectedFile, getToken } from '../../api';
import { AIAnalysisCard } from '../../components/AIAnalysisCard';
import { MapView } from '../../components/MapView';
import { SubtaskChain } from '../../components/SubtaskChain';
import { formatDateTime, LoadingSkeleton, PriorityBadge, StatusBadge, useToast } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import type { AttachmentItem, Department, GrievanceDetail as GD } from '../../types';

const AuthMediaPreview: React.FC<{ att: AttachmentItem }> = ({ att }) => {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  useEffect(() => {
    if (att.file_type !== 'image' && att.file_type !== 'audio' && att.file_type !== 'video') return;
    let active = true;
    const token = getToken();
    fetch(apiUrl(att.download_url), { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => {
        if (b && active) setBlobUrl(URL.createObjectURL(b));
      })
      .catch(() => null);
    return () => {
      active = false;
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [att.id]);

  return (
    <div className="rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] p-3 space-y-2 text-[12px]">
      {att.file_type === 'image' && blobUrl && (
        <img src={blobUrl} alt={att.original_filename} className="w-full h-36 object-cover rounded-[6px]" />
      )}
      {att.file_type === 'video' && blobUrl && (
        <video controls src={blobUrl} className="w-full max-h-44 rounded-[6px] bg-black" />
      )}
      {att.file_type === 'audio' && blobUrl && (
        <audio controls src={blobUrl} className="w-full" />
      )}
      <div className="flex items-center justify-between gap-2">
        <span className="truncate font-medium text-[#0B1F3A]">
          {att.is_proof ? '[Proof] ' : ''}{att.original_filename}
        </span>
        <button
          onClick={() => downloadProtectedFile(att.download_url, att.original_filename)}
          className="inline-flex items-center gap-1 text-[#1D4ED8] hover:underline shrink-0"
        >
          <Download className="w-3.5 h-3.5" /> Save
        </button>
      </div>
    </div>
  );
};

export const GovGrievanceDetail: React.FC = () => {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();

  const [g, setG] = useState<GD | null>(null);
  const [depts, setDepts] = useState<Department[]>([]);
  const [officers, setOfficers] = useState<any[]>([]);
  const [note, setNote] = useState('');
  const [remark, setRemark] = useState('');
  const [visibility, setVisibility] = useState<'citizen' | 'internal' | 'inter_dept'>('citizen');
  const [addDeptId, setAddDeptId] = useState<number | ''>('');
  const [addTaskTitle, setAddTaskTitle] = useState('');
  const [reassignOfficerId, setReassignOfficerId] = useState<number | ''>('');
  const [routeDeptId, setRouteDeptId] = useState<number | ''>('');
  const [misrouteReason, setMisrouteReason] = useState('');
  const [escalateReason, setEscalateReason] = useState('');
  const [reopenReason, setReopenReason] = useState('');
  const [uploadingProof, setUploadingProof] = useState(false);
  const [inspections, setInspections] = useState<any[]>([]);
  const [inspOutcome, setInspOutcome] = useState<'SCHEDULED' | 'REQUIRES_ACTION' | 'FOLLOW_UP_NEEDED' | 'RESOLVED'>('SCHEDULED');
  const [inspRemarks, setInspRemarks] = useState('');
  const [inspAction, setInspAction] = useState('');

  const load = () => {
    apiFetch<GD>(`/api/grievances/${id}`).then((data) => {
      setG(data);
      setRouteDeptId(data.primary_department_id);
    }).catch((e) => toast.push(e.message, 'error'));
    apiFetch<any[]>(`/api/grievances/${id}/inspections`).then(setInspections).catch(() => []);
  };

  useEffect(() => {
    load();
    apiFetch<Department[]>('/api/public/departments').then(setDepts).catch(() => []);
    apiFetch<any[]>('/api/grievances/officers/list').then(setOfficers).catch(() => []);
  }, [id]);

  if (!g) return <LoadingSkeleton rows={6} />;

  const doPost = async (url: string, body: any, okMsg: string) => {
    try {
      await apiFetch(url, { method: 'POST', body: JSON.stringify(body) });
      toast.push(okMsg, 'success');
      load();
    } catch (e: any) {
      toast.push(e.message, 'error');
    }
  };

  const uploadProof = async (fileList: FileList | null) => {
    if (!fileList || !fileList[0]) return;
    setUploadingProof(true);
    try {
      const fd = new FormData();
      fd.append('file', fileList[0]);
      fd.append('is_proof', 'true');
      await apiFetch(`/api/grievances/${g.id}/attachments`, { method: 'POST', body: fd });
      toast.push('Work evidence uploaded.', 'success');
      load();
    } catch (e: any) {
      toast.push(e.message, 'error');
    } finally {
      setUploadingProof(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link to={user?.role === 'super_admin' ? '/gov/all-complaints' : '/gov/received'} className="inline-flex items-center gap-1.5 text-[14px] text-slate-600 hover:text-[#0B1F3A]">
          <ArrowLeft className="w-4 h-4" /> Back to Complaints
        </Link>
        <div className="flex items-center gap-2">
          <button onClick={load} className="inline-flex items-center gap-1.5 px-3 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]"><RefreshCw className="w-3.5 h-3.5" /> Refresh</button>
          <button onClick={() => window.print()} className="inline-flex items-center gap-1.5 px-3 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]"><Printer className="w-3.5 h-3.5" /> Print Report</button>
        </div>
      </div>

      {/* Header & Parent Status */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="text-[12px] text-slate-500 tabular-nums">
              Parent ID: <strong className="text-[#0B1F3A]">{g.tracking_id}</strong> · Citizen: {g.citizen_name} ({g.citizen_email_masked}
              {g.citizen_phone_masked ? ` · ${g.citizen_phone_masked}` : ''})
            </div>
            <h1 className="text-[22px] font-semibold text-[#0B1F3A] mt-0.5">{g.title}</h1>
            <div className="text-[13px] text-slate-600 mt-1">
              {g.primary_department_name} · {[g.ward, g.mandal, g.district, g.state].filter(Boolean).join(', ')}
              {g.sla_due_at && ` · SLA: ${formatDateTime(g.sla_due_at)}`}
            </div>
            <div className="text-[12px] text-slate-500 mt-1">
              External Portal: {g.external_portal_ref || 'None'} ({g.external_integration_status})
              {g.acknowledged_at && ` · Acknowledged: ${formatDateTime(g.acknowledged_at)}`}
              {g.accepted_at && ` · Accepted: ${formatDateTime(g.accepted_at)}`}
            </div>
          </div>
          <div className="flex flex-col items-end gap-1.5">
            <span className="text-[12px] text-slate-500">Parent Complaint Status</span>
            <div className="flex items-center gap-2">
              <PriorityBadge priority={g.priority} />
              <StatusBadge status={g.status} />
            </div>
          </div>
        </div>

        <div className="space-y-2 text-[14px] text-slate-700">
          {g.description && <p>{g.description}</p>}
          {g.translated_text && g.original_language !== 'en' && (
            <div className="rounded-[8px] bg-blue-50 border border-blue-200 p-3 text-[13px] text-blue-900">
              <strong>Translated ({g.original_language}):</strong> {g.translated_text}
            </div>
          )}
          {g.voice_transcript && (
            <div className="rounded-[8px] bg-[#F8FAFC] border border-[#E2E8F0] p-3 text-[13px]">
              <strong>Voice Transcript:</strong> {g.voice_transcript}
            </div>
          )}
        </div>

        {/* Media Gallery */}
        <div className="pt-4 border-t border-[#E2E8F0] space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[15px] font-semibold text-[#0B1F3A]">Photographs, Audio & Work Evidence ({g.attachments.length})</h2>
            <label className="inline-flex items-center gap-1.5 px-3 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium cursor-pointer hover:border-[#1D4ED8]">
              <UploadCloud className="w-4 h-4" /> {uploadingProof ? 'Uploading...' : 'Upload Work Evidence'}
              <input type="file" accept="image/*,video/*,application/pdf,audio/*" className="hidden" onChange={(e) => uploadProof(e.target.files)} />
            </label>
          </div>
          {g.attachments.length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {g.attachments.map((att) => <AuthMediaPreview key={att.id} att={att} />)}
            </div>
          )}
        </div>

        {/* Official Workflow Buttons */}
        {(() => {
          const openSubtasks = g.subtasks.filter((s) =>
            ['IN_PROGRESS', 'PENDING', 'BLOCKED_BY_DEPENDENCY', 'ESCALATED'].includes(s.status)
          );
          const blockedClose = openSubtasks.length > 0;
          return (
            <div className="pt-4 border-t border-[#E2E8F0] space-y-3">
              <input
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Progress note, resolution summary, or clarification request..."
                className="w-full h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[14px]"
              />
              <div className="flex flex-wrap gap-2">
                {!g.acknowledged_at && (
                  <button onClick={() => doPost(`/api/grievances/${g.id}/acknowledge`, {}, 'Complaint acknowledged.')} className="inline-flex items-center gap-1 px-3.5 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A]">
                    <Check className="w-3.5 h-3.5" /> Acknowledge Complaint
                  </button>
                )}
                {!g.accepted_at && (
                  <button onClick={() => doPost(`/api/grievances/${g.id}/accept`, {}, 'Complaint accepted & started.')} className="inline-flex items-center gap-1 px-3.5 h-9 rounded-[8px] bg-[#0B1F3A] text-white text-[13px] font-medium">
                    <Check className="w-3.5 h-3.5" /> Accept Complaint
                  </button>
                )}
                <button onClick={() => doPost(`/api/grievances/${g.id}/status`, { status: 'IN_PROGRESS', note }, 'Work started / progress updated.')} className="px-3.5 h-9 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium">Start Work / Update Progress</button>
                <button onClick={() => doPost(`/api/grievances/${g.id}/status`, { status: 'NEEDS_INFO', note }, 'Clarification requested from citizen.')} className="px-3.5 h-9 rounded-[8px] border border-[#EA580C] text-[#EA580C] text-[13px] font-medium">Request Citizen Clarification</button>
                <button
                  disabled={blockedClose}
                  title={blockedClose ? 'Complete all open departmental tasks below first.' : 'Close complaint and notify citizen'}
                  onClick={() => doPost(`/api/grievances/${g.id}/status`, { status: 'RESOLVED', note }, 'Parent complaint resolved — citizen notified.')}
                  className="px-3.5 h-9 rounded-[8px] bg-[#15803D] text-white text-[13px] font-medium disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  Close Parent Case
                </button>
              </div>
              {blockedClose && (
                <div className="rounded-[8px] border border-orange-200 bg-orange-50 px-3.5 py-2.5 text-[13px] text-orange-900 flex flex-wrap items-center justify-between gap-2">
                  <span>
                    Complete <strong>{openSubtasks.length} open departmental task(s)</strong> ({openSubtasks.map((s) => `Step ${s.step_order}: ${s.department_name}`).join(', ')}) below — or waive with reason — before closing this case.
                  </span>
                  <a href="#shared-tasks" className="font-semibold underline whitespace-nowrap">
                    Go to Tasks ↓
                  </a>
                </div>
              )}
            </div>
          );
        })()}

        {/* Escalate / Reopen */}
        <div className="pt-4 border-t border-[#E2E8F0] grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="flex gap-2">
            <input value={escalateReason} onChange={(e) => setEscalateReason(e.target.value)} placeholder="Escalation reason..." className="flex-1 h-9 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
            <button disabled={escalateReason.trim().length < 5} onClick={() => { doPost(`/api/grievances/${g.id}/escalate`, { reason: escalateReason.trim() }, 'Escalated for review.'); setEscalateReason(''); }} className="inline-flex items-center gap-1 px-3 h-9 rounded-[8px] border border-[#DC2626] text-[#DC2626] text-[12px] font-medium disabled:opacity-40 whitespace-nowrap">
              <AlertTriangle className="w-3.5 h-3.5" /> Escalate
            </button>
          </div>
          {g.status === 'RESOLVED' && (user?.role === 'super_admin' || user?.role === 'dept_admin') && (
            <div className="flex gap-2">
              <input value={reopenReason} onChange={(e) => setReopenReason(e.target.value)} placeholder="Reason to reopen..." className="flex-1 h-9 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
              <button disabled={reopenReason.trim().length < 5} onClick={() => { doPost(`/api/grievances/${g.id}/reopen`, { reason: reopenReason.trim() }, 'Complaint reopened.'); setReopenReason(''); }} className="px-3 h-9 rounded-[8px] border border-[#EA580C] text-[#EA580C] text-[12px] font-medium disabled:opacity-40 whitespace-nowrap">
                Reopen Case
              </button>
            </div>
          )}
        </div>

        {/* Officer Assignment */}
        {(user?.role === 'dept_admin' || user?.role === 'super_admin') && (
          <div className="pt-4 border-t border-[#E2E8F0] space-y-2.5">
            <div className="text-[13px] font-semibold text-[#0B1F3A]">Officer Assignment</div>
            <div className="flex flex-wrap gap-2 items-center">
              {user.role === 'super_admin' && (
                <>
                  <select value={routeDeptId} onChange={(e) => setRouteDeptId(e.target.value ? Number(e.target.value) : '')} className="h-9 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px] bg-white">
                    {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                  <button
                    onClick={() => doPost(`/api/admin/complaints/${g.id}/approve-routing`, { department_id: routeDeptId ? Number(routeDeptId) : undefined, officer_id: reassignOfficerId ? Number(reassignOfficerId) : undefined, note: 'Admin routing verification.' }, 'Department routing updated/approved.')}
                    className="px-3.5 h-9 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium"
                  >
                    Approve / Correct Routing
                  </button>
                </>
              )}
              <select value={reassignOfficerId} onChange={(e) => setReassignOfficerId(e.target.value ? Number(e.target.value) : '')} className="h-9 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px] bg-white">
                <option value="">Select officer to assign...</option>
                {officers.map((o) => <option key={o.id} value={o.id}>{o.full_name} ({o.department_name} · {o.active_load})</option>)}
              </select>
              <button disabled={!reassignOfficerId} onClick={() => doPost(`/api/grievances/${g.id}/assign`, { officer_id: Number(reassignOfficerId), note: 'Admin assignment.' }, 'Officer assigned.')} className="px-3.5 h-9 rounded-[8px] bg-[#0B1F3A] text-white text-[13px] font-medium disabled:opacity-40">
                Assign Officer
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Multi-Dept Subtasks */}
      <div id="shared-tasks" className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4 scroll-mt-20">
        <div className="flex items-center gap-2">
          <GitMerge className="w-5 h-5 text-[#1D4ED8]" />
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Shared Departmental Tasks (Separate from Parent Status)</h2>
        </div>
        <SubtaskChain
          subtasks={g.subtasks}
          viewerRole={user?.role}
          viewerDeptId={user?.department_id}
          viewerId={user?.id}
          onAcknowledge={(sid) => doPost(`/api/subtasks/${sid}/acknowledge`, {}, 'Task acknowledged.')}
          onAccept={(sid) => doPost(`/api/subtasks/${sid}/accept`, {}, 'Task accepted.')}
          onStart={(sid) => doPost(`/api/subtasks/${sid}/start`, {}, 'Task started.')}
          onComplete={(sid, completion_notes, condition_answer) => doPost(`/api/subtasks/${sid}/complete`, { completion_notes, condition_answer }, 'Task completed — downstream unlocked.')}
          onWaive={(sid, reason) => doPost(`/api/subtasks/${sid}/waive`, { reason }, 'Task waived.')}
          onDeadline={async (sid, sla_due_at, reason) => {
            await apiFetch(`/api/subtasks/${sid}/deadline`, { method: 'PATCH', body: JSON.stringify({ sla_due_at, reason }) });
            toast.push('Task deadline updated.', 'success');
            load();
          }}
          onRemove={(sid, reason) => doPost(`/api/subtasks/${sid}/remove`, { reason }, 'Assignment removed with audit log.')}
        />
        <div className="pt-3 border-t border-[#E2E8F0] flex flex-col sm:flex-row gap-2">
          <select value={addDeptId} onChange={(e) => setAddDeptId(e.target.value ? Number(e.target.value) : '')} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="">Request / Forward Supporting Dept...</option>
            {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <input value={addTaskTitle} onChange={(e) => setAddTaskTitle(e.target.value)} placeholder="Supporting task description..." className="flex-1 h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
          <button disabled={!addDeptId || addTaskTitle.trim().length < 3} onClick={() => { doPost(`/api/grievances/${g.id}/subtasks`, { department_id: Number(addDeptId), title: addTaskTitle.trim() }, 'Supporting department linked.'); setAddDeptId(''); setAddTaskTitle(''); }} className="px-4 h-10 rounded-[8px] border border-[#1D4ED8] text-[#1D4ED8] text-[13px] font-medium disabled:opacity-40 whitespace-nowrap">
            Add Supporting Dept
          </button>
        </div>
      </div>

      {/* Remarks */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
        <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Official Remarks, Citizen Responses & Inter-Dept Thread</h2>
        <div className="space-y-2.5 max-h-64 overflow-y-auto">
          {g.remarks.length === 0 ? (
            <p className="text-[13px] text-slate-500">No remarks yet.</p>
          ) : (
            g.remarks.map((r) => (
              <div key={r.id} className="rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-[13px]">
                <div className="flex flex-wrap justify-between gap-2 text-[12px] text-slate-500 mb-1">
                  <span>
                    <strong className="text-[#0B1F3A]">{r.author_name}</strong>
                    <span className="ml-2 px-2 py-0.5 rounded-full bg-white border border-[#E2E8F0]">{r.visibility}</span>
                  </span>
                  <span>{formatDateTime(r.created_at)}</span>
                </div>
                <p className="text-slate-700">{r.content}</p>
              </div>
            ))
          )}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); if (remark.trim()) { doPost(`/api/grievances/${g.id}/remarks`, { visibility, content: remark.trim() }, 'Remark added.'); setRemark(''); } }} className="flex flex-col sm:flex-row gap-2">
          <select value={visibility} onChange={(e) => setVisibility(e.target.value as any)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="citizen">Citizen Visible</option>
            <option value="inter_dept">Inter-Dept Coordination</option>
            <option value="internal">Internal Note</option>
          </select>
          <input value={remark} onChange={(e) => setRemark(e.target.value)} placeholder="Write official remark..." className="flex-1 h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
          <button type="submit" className="inline-flex items-center justify-center gap-1.5 px-4 h-10 rounded-[8px] bg-[#1D4ED8] text-white text-[13px] font-medium">
            <Send className="w-4 h-4" /> Post
          </button>
        </form>
      </div>

      {/* Field Inspection & Action Reports */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
        <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Field Inspections & Action Reports ({inspections.length})</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <select value={inspOutcome} onChange={(e) => setInspOutcome(e.target.value as any)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]">
            <option value="SCHEDULED">Scheduled Site Visit</option>
            <option value="REQUIRES_ACTION">Requires Further Action</option>
            <option value="FOLLOW_UP_NEEDED">Follow-up Needed</option>
            <option value="RESOLVED">Site Verified Resolved</option>
          </select>
          <input value={inspRemarks} onChange={(e) => setInspRemarks(e.target.value)} placeholder="Inspection observations..." className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
          <input value={inspAction} onChange={(e) => setInspAction(e.target.value)} placeholder="Action taken on site..." className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
        </div>
        <button
          onClick={async () => {
            await doPost(`/api/grievances/${g.id}/inspections`, { outcome: inspOutcome, remarks: inspRemarks, action_taken: inspAction }, 'Field inspection recorded.');
            setInspRemarks('');
            setInspAction('');
          }}
          className="px-4 h-9 rounded-[8px] bg-[#0B1F3A] text-white text-[13px] font-medium"
        >
          Log Field Inspection
        </button>
        {inspections.length > 0 && (
          <div className="space-y-2 pt-2 border-t border-[#E2E8F0]">
            {inspections.map((ins) => (
              <div key={ins.id} className="rounded-[8px] bg-[#F8FAFC] border border-[#E2E8F0] p-3 text-[13px] flex flex-wrap justify-between gap-2">
                <div>
                  <div className="font-medium text-[#0B1F3A]">{ins.inspector_name} ({ins.department_name})</div>
                  {ins.remarks && <div className="text-slate-600">{ins.remarks}</div>}
                  {ins.action_taken && <div className="text-emerald-800 text-[12px]">Action: {ins.action_taken}</div>}
                </div>
                <div className="text-right shrink-0">
                  <StatusBadge status={ins.outcome} />
                  <div className="text-[12px] text-slate-400 mt-1 tabular-nums">{formatDateTime(ins.inspection_date)}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Audit Timeline & Escalations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Complete Status History</h2>
          <div className="space-y-2 max-h-64 overflow-y-auto text-[13px]">
            {g.history.map((h) => (
              <div key={h.id} className="border-l-2 border-[#E2E8F0] pl-3 py-1">
                <div className="font-medium text-[#0B1F3A]">{h.new_status.replace(/_/g, ' ')}</div>
                <div className="text-slate-600 text-[12px]">{h.note}</div>
                <div className="text-slate-400 text-[12px] tabular-nums">{h.changed_by_name} · {formatDateTime(h.created_at)}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Escalation Records ({g.escalations.length})</h2>
          {g.escalations.length === 0 ? (
            <p className="text-[13px] text-slate-500">No escalations recorded on this complaint.</p>
          ) : (
            <div className="space-y-2 text-[13px]">
              {g.escalations.map((esc) => (
                <div key={esc.id} className="rounded-[8px] border border-red-200 bg-red-50 p-3">
                  <div className="font-semibold text-red-900">Level {esc.level} → {esc.escalated_to_role}</div>
                  <div className="text-red-800 text-[12px]">{esc.reason}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {g.latest_ai && <AIAnalysisCard analysis={g.latest_ai} />}

      {g.latitude != null && g.longitude != null && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Reported Location Pin</h2>
          <MapView center={[g.latitude, g.longitude]} zoom={14} height={260} points={[{ lat: g.latitude, lng: g.longitude, label: g.tracking_id, sublabel: g.title }]} />
        </div>
      )}

      {user?.role === 'officer' && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 flex flex-col sm:flex-row gap-2 items-center">
          <input value={misrouteReason} onChange={(e) => setMisrouteReason(e.target.value)} placeholder="Flag misrouted & request reassignment..." className="flex-1 h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px] w-full" />
          <button disabled={misrouteReason.trim().length < 5} onClick={() => { doPost(`/api/grievances/${g.id}/request-reassignment`, { reason: misrouteReason.trim() }, 'Reassignment request sent.'); setMisrouteReason(''); }} className="px-4 h-10 rounded-[8px] border border-[#EA580C] text-[#EA580C] text-[13px] font-medium whitespace-nowrap disabled:opacity-40">
            Request Reassignment
          </button>
        </div>
      )}
    </div>
  );
};
