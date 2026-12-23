import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Building2, LogIn, ShieldCheck, Users } from 'lucide-react';
import { PublicFooter, PublicNavbar } from '../components/Layout';
import { useAuth } from '../context/AuthContext';
import { useLang } from '../context/LangContext';

export const LandingPage: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLang();

  const portalHref = (portal: 'citizen' | 'government' | 'admin') => {
    if (portal === 'citizen') return user?.role === 'citizen' ? '/citizen' : '/auth?portal=citizen';
    if (portal === 'government') {
      return user && (user.role === 'officer' || user.role === 'dept_admin') ? '/gov' : '/auth?portal=government';
    }
    return user?.role === 'super_admin' ? '/admin' : '/auth?portal=admin';
  };

  const loginHref = user
    ? user.role === 'citizen'
      ? '/citizen'
      : user.role === 'super_admin'
      ? '/admin'
      : '/gov'
    : '/auth';

  return (
    <div className="min-h-screen flex flex-col bg-[#F8FAFC]">
      <PublicNavbar />

      <main className="flex-1 flex flex-col justify-center">
        {/* Clean Hero */}
        <section className="max-w-5xl mx-auto w-full px-4 sm:px-6 py-16 sm:py-20 text-center space-y-6">
          <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-white border border-[#D5D4CE] text-[13px] font-medium text-[#14083A]">
            <span className="font-semibold vxr-highlight">VOXORA</span>
            <span className="text-[#6B6785]">·</span>
            <span>{t('tagline')}</span>
          </div>

          <h1 className="font-display text-[34px] sm:text-[50px] font-bold tracking-tight text-[#4A4A4A] leading-[1.12] max-w-3xl mx-auto">
            {t('heroTitle')}
            <span className="block w-20 h-[4px] vxr-accent-bar rounded-full mx-auto mt-4" />
          </h1>

          <p className="text-[15px] sm:text-[16px] text-slate-600 max-w-xl mx-auto leading-relaxed">
            Sign in to your portal below to report issues with text, voice, photo, or video — and coordinate action across departments.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
            <Link
              to={loginHref}
              className="inline-flex items-center gap-2 px-6 h-12 rounded-[10px] bg-[#1D4ED8] text-white text-[15px] font-medium hover:bg-blue-800 transition"
            >
              <LogIn className="w-4 h-4" strokeWidth={1.75} />
              {user ? t('openPortal') : t('signIn')}
            </Link>
            <Link
              to="/track"
              className="inline-flex items-center gap-2 px-5 h-12 rounded-[10px] border border-[#E2E8F0] bg-white text-[#0B1F3A] text-[15px] font-medium hover:border-[#1D4ED8] transition"
            >
              {t('trackBtn')}
            </Link>
          </div>
        </section>

        {/* 3 Clear Portals */}
        <section className="max-w-5xl mx-auto w-full px-4 sm:px-6 pb-16">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <Link
              to={portalHref('citizen')}
              className="group rounded-[14px] border border-[#E2E8F0] bg-white p-6 hover:border-[#15803D] hover:shadow-sm transition flex flex-col gap-3"
            >
              <div className="w-11 h-11 rounded-[10px] bg-emerald-50 flex items-center justify-center">
                <Users className="w-5 h-5 text-[#15803D]" strokeWidth={1.75} />
              </div>
              <h2 className="text-[18px] font-semibold text-[#0B1F3A]">{t('citizenPortalFull')}</h2>
              <p className="text-[14px] text-slate-600 flex-1">
                Submit complaints by photo, video, voice, or text and track progress.
              </p>
              <span className="inline-flex items-center gap-1.5 text-[14px] font-medium text-[#15803D] group-hover:underline">
                {t('signIn')} <ArrowRight className="w-4 h-4" />
              </span>
            </Link>

            <Link
              to={portalHref('government')}
              className="group rounded-[14px] border border-[#E2E8F0] bg-white p-6 hover:border-[#1D4ED8] hover:shadow-sm transition flex flex-col gap-3"
            >
              <div className="w-11 h-11 rounded-[10px] bg-blue-50 flex items-center justify-center">
                <Building2 className="w-5 h-5 text-[#1D4ED8]" strokeWidth={1.75} />
              </div>
              <h2 className="text-[18px] font-semibold text-[#0B1F3A]">{t('govPortalFull')}</h2>
              <p className="text-[14px] text-slate-600 flex-1">
                Manage assigned complaints, site inspections, and multi-department tasks.
              </p>
              <span className="inline-flex items-center gap-1.5 text-[14px] font-medium text-[#1D4ED8] group-hover:underline">
                {t('signIn')} <ArrowRight className="w-4 h-4" />
              </span>
            </Link>

            <Link
              to={portalHref('admin')}
              className="group rounded-[14px] border border-[#E2E8F0] bg-white p-6 hover:border-[#EA580C] hover:shadow-sm transition flex flex-col gap-3"
            >
              <div className="w-11 h-11 rounded-[10px] bg-orange-50 flex items-center justify-center">
                <ShieldCheck className="w-5 h-5 text-[#EA580C]" strokeWidth={1.75} />
              </div>
              <h2 className="text-[18px] font-semibold text-[#0B1F3A]">{t('adminPortalFull')}</h2>
              <p className="text-[14px] text-slate-600 flex-1">
                Oversee all complaints, departments, escalations, reports, and notices.
              </p>
              <span className="inline-flex items-center gap-1.5 text-[14px] font-medium text-[#EA580C] group-hover:underline">
                {t('signIn')} <ArrowRight className="w-4 h-4" />
              </span>
            </Link>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
};
