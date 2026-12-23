import React from 'react';
import { AlertTriangle, GitMerge, UserCheck } from 'lucide-react';
import type { MultimodalAnalyzeResponse } from '../types';

interface AIAnalysisCardProps {
  analysis: MultimodalAnalyzeResponse;
}

export const AIAnalysisCard: React.FC<AIAnalysisCardProps> = ({ analysis }) => (
  <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
    <div>
      <h3 className="text-[16px] font-semibold text-[#0B1F3A]">AI Routing Summary</h3>
      <p className="text-[14px] text-slate-600 mt-1">{analysis.detected_issue}</p>
    </div>

    {analysis.conflict_alert && (
      <div className="flex items-start gap-2.5 rounded-[8px] border border-orange-200 bg-orange-50 p-3 text-[13px] text-orange-900">
        <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#EA580C]" />
        <span>{analysis.conflict_alert}</span>
      </div>
    )}

    <div className="pt-2 border-t border-[#E2E8F0]">
      <div className="text-[12px] font-medium text-slate-500 uppercase tracking-wide mb-1">
        Assigned Department
      </div>
      <div className="text-[15px] font-semibold text-[#0B1F3A]">{analysis.primary_sector}</div>
    </div>

    {analysis.additional_sectors?.length > 0 && (
      <div className="pt-3 border-t border-[#E2E8F0]">
        <div className="flex items-center gap-1.5 text-[13px] font-semibold text-[#0B1F3A] mb-2">
          <GitMerge className="w-4 h-4 text-[#1D4ED8]" /> Multi-Department Execution Plan
        </div>
        <div className="space-y-2">
          <div className="text-[13px] flex flex-wrap items-center gap-2">
            <span className="font-semibold text-[#0B1F3A]">1. {analysis.primary_sector}</span>
            <span className="text-[12px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-800">Lead Nodal</span>
          </div>
          {analysis.additional_sectors.map((s) => (
            <div key={`${s.step_order}-${s.sector}`} className="text-[13px] flex flex-wrap items-center gap-2 pl-4 border-l-2 border-[#E2E8F0]">
              <span className="font-medium text-[#0B1F3A]">{s.step_order}. {s.sector}</span>
              <span className="text-slate-600">— {s.task}</span>
              {s.is_conditional && (
                <span className="text-[12px] px-2 py-0.5 rounded-full bg-orange-50 text-orange-800">Conditional</span>
              )}
            </div>
          ))}
        </div>
      </div>
    )}

    {analysis.matched_officers?.length > 0 && (
      <div className="pt-3 border-t border-[#E2E8F0]">
        <div className="flex items-center gap-1.5 text-[13px] font-semibold text-[#0B1F3A] mb-2">
          <UserCheck className="w-4 h-4 text-[#15803D]" /> Notified Officer(s)
        </div>
        <div className="space-y-1.5">
          {analysis.matched_officers.map((o) => (
            <div key={`${o.department_id}-${o.officer_id}`} className="text-[13px] text-slate-700">
              <strong className="text-[#0B1F3A]">{o.full_name}</strong> ({o.department_name})
            </div>
          ))}
        </div>
      </div>
    )}
  </div>
);
