import React from 'react';
import { useLang } from '../context/LangContext';

interface LogoProps {
  compact?: boolean;
  dark?: boolean;
}

export const Logo: React.FC<LogoProps> = ({ compact = false, dark = false }) => {
  const { t } = useLang();
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <svg width="32" height="32" viewBox="0 0 36 36" fill="none" aria-hidden="true">
        <rect width="36" height="36" rx="9" fill={dark ? '#FFFFE3' : '#4A4A4A'} />
        <path d="M9 18v0M13 13v10M18 9v18M23 14v8M27 18v0" stroke={dark ? '#4A4A4A' : '#FFFFE3'} strokeWidth="2.2" strokeLinecap="round" />
        <circle cx="9" cy="18" r="2" fill="#CBCBCB" />
        <circle cx="27" cy="18" r="2" fill="#CBCBCB" />
        <circle cx="18" cy="18" r="1.9" fill="#6D8196" />
      </svg>
      {!compact && (
        <div className="leading-tight">
          <div className={`text-[16px] font-bold tracking-[0.06em] ${dark ? 'text-[#FFFFE3]' : 'text-[#4A4A4A]'}`}>
            VOXORA
          </div>
          <div className={`text-[11px] font-medium ${dark ? 'text-[#FFFFE3]/80' : 'text-[#6E6E6E]'}`}>
            {t('tagline')}
          </div>
        </div>
      )}
    </div>
  );
};
