import React from 'react';
import { Link } from 'react-router-dom';
import { Camera, GitMerge, MapPin, Mic, PhoneCall, Search } from 'lucide-react';
import { PublicFooter, PublicNavbar } from '../components/Layout';
import { useLang } from '../context/LangContext';

export const HelpSupportPage: React.FC = () => {
  const { t } = useLang();
  const guides = [
    { icon: Camera, title: 'Upload a Photo', body: 'Tap "Register a Complaint", click the camera/photo box, and attach up to 4 clear pictures of the problem.' },
    { icon: Mic, title: 'Record Your Voice', body: 'Choose English or Telugu, tap "Start Mic", and simply speak your problem — no typing needed.' },
    { icon: MapPin, title: 'Pin Your Location', body: 'Tap "Use My Location (GPS)" or click your street on the map so the right ward officer receives it.' },
    { icon: GitMerge, title: 'Problems Needing 2+ Departments', body: 'If power failure stops water supply or a fallen pole blocks a road, VOXORA creates linked tasks under one single ID.' },
    { icon: Search, title: 'Track Any Time', body: 'Use your VXR-2026-... tracking ID on the Track page to view live progress without sharing personal data.' },
  ];

  return (
    <div className="min-h-screen flex flex-col bg-[#F8FAFC]">
      <PublicNavbar />
      <main className="flex-1 max-w-5xl mx-auto w-full px-4 sm:px-6 py-12 space-y-8">
        <div>
          <h1 className="text-[28px] font-semibold text-[#0B1F3A]">Help & Citizen Support</h1>
          <p className="text-[15px] text-slate-600 mt-1">Simple guide for using VOXORA on any phone or computer.</p>
        </div>

        <div className="rounded-[12px] border border-red-200 bg-red-50 p-5 flex items-start gap-3 text-red-900">
          <PhoneCall className="w-5 h-5 shrink-0 mt-0.5 text-[#DC2626]" />
          <div className="text-[14px]">
            <div className="font-semibold">{t('emergencyTitle')}</div>
            <p className="mt-1">{t('emergencyBody')}</p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {guides.map((g) => {
            const Icon = g.icon;
            return (
              <div key={g.title} className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-2">
                <Icon className="w-5 h-5 text-[#1D4ED8]" strokeWidth={1.75} />
                <h2 className="text-[16px] font-semibold text-[#0B1F3A]">{g.title}</h2>
                <p className="text-[14px] text-slate-600">{g.body}</p>
              </div>
            );
          })}
        </div>

        <div className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-[16px] font-semibold text-[#0B1F3A]">Ready to report a civic issue?</h2>
            <p className="text-[13px] text-slate-600">You can also switch between English and తెలుగు using the top-right button, or press Listen to hear the page read aloud.</p>
          </div>
          <Link to="/auth" className="px-5 h-11 inline-flex items-center rounded-[8px] bg-[#1D4ED8] text-white text-[14px] font-medium">
            {t('registerBtn')}
          </Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
};
