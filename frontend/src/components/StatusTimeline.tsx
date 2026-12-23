import React from 'react';
import { Check } from 'lucide-react';

const STAGES = [
  'Submitted',
  'AI Analyzed',
  'Dept Assigned',
  'Officer Assigned',
  'In Progress',
  'Resolved',
  'Feedback',
];

function stageIndex(status: string, hasFeedback: boolean): number {
  if (hasFeedback) return 6;
  switch (status) {
    case 'SUBMITTED':
      return 0;
    case 'AI_ANALYZED':
      return 1;
    case 'ASSIGNED':
      return 3;
    case 'IN_PROGRESS':
    case 'NEEDS_INFO':
    case 'REOPENED':
    case 'ESCALATED':
      return 4;
    case 'RESOLVED':
      return 5;
    default:
      return 2;
  }
}

export const StatusTimeline: React.FC<{ status: string; hasFeedback?: boolean }> = ({
  status,
  hasFeedback = false,
}) => {
  const active = stageIndex(status, hasFeedback);
  return (
    <div className="overflow-x-auto pb-2">
      <div className="flex items-center min-w-[600px]">
        {STAGES.map((label, idx) => {
          const done = idx < active || (idx === 6 && hasFeedback);
          const current = idx === active && !done;
          return (
            <React.Fragment key={label}>
              <div className="flex flex-col items-center gap-1.5 shrink-0 w-20">
                <div
                  className={`w-7 h-7 rounded-full flex items-center justify-center text-[12px] font-medium border ${
                    done
                      ? 'bg-[#15803D] text-white border-[#15803D]'
                      : current
                      ? 'bg-[#1D4ED8] text-white border-[#1D4ED8]'
                      : 'bg-white text-slate-400 border-[#E2E8F0]'
                  }`}
                >
                  {done ? <Check className="w-4 h-4" strokeWidth={2} /> : idx + 1}
                </div>
                <span className={`text-[12px] text-center leading-tight ${current || done ? 'text-[#0B1F3A] font-medium' : 'text-slate-400'}`}>
                  {label}
                </span>
              </div>
              {idx < STAGES.length - 1 && (
                <div className={`flex-1 h-[2px] -mt-5 ${idx < active ? 'bg-[#15803D]' : 'bg-[#E2E8F0]'}`} />
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};
