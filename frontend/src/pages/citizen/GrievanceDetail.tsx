import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Download, Printer, Send, Star } from 'lucide-react';
import { apiFetch, downloadProtectedFile } from '../../api';
import { StatusTimeline } from '../../components/StatusTimeline';
import { SubtaskChain } from '../../components/SubtaskChain';
import { formatDateTime, LoadingSkeleton, StatusBadge, useToast } from '../../components/ui';
import type { GrievanceDetail as GD } from '../../types';

export const GrievanceDetail: React.FC = () => {
  const { id } = useParams();
  const toast = useToast();
  const [g, setG] = useState<GD | null>(null);
  const [message, setMessage] = useState('');
  const [reopenReason, setReopenReason] = useState('');
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState('');

  const load = () => {
    apiFetch<GD>(`/api/grievances/${id}`).then(setG).catch((e) => toast.push(e.message, 'error'));
  };

  useEffect(() => {
    load();
  }, [id]);

  if (!g) return <LoadingSkeleton rows={5} />;

  const sendReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!message.trim()) return;
    await apiFetch(`/api/grievances/${g.id}/remarks`, {
      method: 'POST',
      body: JSON.stringify({ visibility: 'citizen', content: message.trim() }),
    });
    setMessage('');
    toast.push('Message sent.', 'success');
    load();
  };

  const handleReopen = async () => {
    if (reopenReason.trim().length < 5) return;
    try {
      await apiFetch(`/api/grievances/${g.id}/reopen`, {
        method: 'POST',
        body: JSON.stringify({ reason: reopenReason.trim() }),
      });
      setReopenReason('');
      toast.push('Grievance reopened.', 'success');
      load();
    } catch (e: any) {
      toast.push(e.message, 'error');
    }
  };

  const handleFeedback = async () => {
    try {
      await apiFetch(`/api/grievances/${g.id}/feedback`, {
        method: 'POST',
        body: JSON.stringify({ rating, comment }),
      });
      toast.push('Thank you for your feedback!', 'success');
      load();
    } catch (e: any) {
      toast.push(e.message, 'error');
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link to="/citizen" className="inline-flex items-center gap-1.5 text-[14px] text-slate-600 hover:text-[#0B1F3A]">
          <ArrowLeft className="w-4 h-4" /> Back to My Grievances
        </Link>
        <button onClick={() => window.print()} className="inline-flex items-center gap-1.5 px-3.5 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium">
          <Printer className="w-4 h-4" /> Print Receipt
        </button>
      </div>

      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="text-[12px] font-medium text-slate-500 tabular-nums">{g.tracking_id}</div>
            <h1 className="text-[22px] font-semibold text-[#0B1F3A] mt-0.5">{g.title}</h1>
            <p className="text-[13px] text-slate-500 mt-1">
              {g.primary_department_name} · {g.ward}, {g.district}, {g.state}
              {g.assigned_officer_name ? ` · Officer: ${g.assigned_officer_name}` : ''}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge status={g.status} />
          </div>
        </div>

        <StatusTimeline status={g.status} hasFeedback={Boolean(g.feedback)} />

        <div className="pt-4 border-t border-[#E2E8F0] space-y-2 text-[14px] text-slate-700">
          {g.description && <p>{g.description}</p>}
          {g.voice_transcript && (
            <div className="rounded-[8px] bg-[#F8FAFC] p-3 text-[13px]">
              <strong>Voice Transcript:</strong> {g.voice_transcript}
            </div>
          )}
        </div>

        {g.attachments.length > 0 && (
          <div className="pt-4 border-t border-[#E2E8F0] space-y-2">
            <h2 className="text-[15px] font-semibold text-[#0B1F3A]">Evidence & Attachments</h2>
            <div className="flex flex-wrap gap-2">
              {g.attachments.map((att) => (
                <button
                  key={att.id}
                  onClick={() => downloadProtectedFile(att.download_url, att.original_filename)}
                  className="inline-flex items-center gap-2 px-3 py-2 rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] text-[13px] hover:border-[#1D4ED8]"
                >
                  <Download className="w-3.5 h-3.5" /> {att.original_filename}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {g.subtasks.length > 0 && (
        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Coordinated Department Progress</h2>
          <SubtaskChain subtasks={g.subtasks} viewerRole="citizen" />
        </div>
      )}

      {/* Thread */}
      <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
        <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Citizen–Officer Thread</h2>
        <div className="space-y-2.5 max-h-72 overflow-y-auto">
          {g.remarks.length === 0 ? (
            <p className="text-[13px] text-slate-500">No messages yet.</p>
          ) : (
            g.remarks.map((r) => (
              <div key={r.id} className="rounded-[8px] bg-[#F8FAFC] border border-[#E2E8F0] p-3 text-[13px]">
                <div className="flex justify-between gap-2 text-[12px] text-slate-500 mb-1">
                  <strong className="text-[#0B1F3A]">{r.author_name} ({r.author_role.replace('_', ' ')})</strong>
                  <span>{formatDateTime(r.created_at)}</span>
                </div>
                <p className="text-slate-700">{r.content}</p>
              </div>
            ))
          )}
        </div>
        <form onSubmit={sendReply} className="flex gap-2">
          <input
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder={g.status === 'NEEDS_INFO' ? 'Reply to officer request...' : 'Add a message...'}
            className="flex-1 h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[14px]"
          />
          <button type="submit" className="inline-flex items-center gap-1.5 px-4 h-10 rounded-[8px] bg-[#1D4ED8] text-white text-[14px] font-medium">
            <Send className="w-4 h-4" /> Send
          </button>
        </form>
      </div>

      {/* Feedback & Reopen */}
      {g.status === 'RESOLVED' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
            <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Rate Resolution</h2>
            <div className="flex gap-1.5">
              {[1, 2, 3, 4, 5].map((s) => (
                <button key={s} type="button" onClick={() => setRating(s)}>
                  <Star className={`w-6 h-6 ${s <= (g.feedback?.rating ?? rating) ? 'fill-[#EA580C] text-[#EA580C]' : 'text-slate-300'}`} />
                </button>
              ))}
            </div>
            {g.feedback ? (
              <p className="text-[13px] text-slate-600">{g.feedback.comment || 'Feedback submitted.'}</p>
            ) : (
              <>
                <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Optional comment..." className="w-full p-2.5 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
                <button onClick={handleFeedback} className="px-4 h-9 rounded-[8px] bg-[#15803D] text-white text-[13px] font-medium">
                  Submit Feedback
                </button>
              </>
            )}
          </div>
          <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-3">
            <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Issue Not Fixed?</h2>
            <textarea rows={2} value={reopenReason} onChange={(e) => setReopenReason(e.target.value)} placeholder="Provide reason to reopen..." className="w-full p-2.5 rounded-[8px] border border-[#E2E8F0] text-[13px]" />
            <button onClick={handleReopen} disabled={reopenReason.trim().length < 5} className="px-4 h-9 rounded-[8px] border border-[#EA580C] text-[#EA580C] text-[13px] font-medium disabled:opacity-50">
              Reopen Grievance
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
