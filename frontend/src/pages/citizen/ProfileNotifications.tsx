import React, { useEffect, useState } from 'react';
import { CheckCircle2, Info, Mail, Phone, ShieldCheck } from 'lucide-react';
import { apiFetch } from '../../api';
import { formatDateTime, useToast } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { LANGUAGES, type NotificationItem } from '../../types';
import {
  confirmFirebasePhoneOtp,
  isFirebasePhoneConfigured,
  sendFirebasePhoneOtp,
  type ConfirmationResult,
} from '../../firebase';

interface AuthConfig {
  smtp_configured: boolean;
  sms_configured: boolean;
  firebase_phone_configured?: boolean;
  sms_provider: string;
}

export const ProfileNotifications: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const toast = useToast();
  const [notifs, setNotifs] = useState<NotificationItem[]>([]);
  const [authCfg, setAuthCfg] = useState<AuthConfig | null>(null);

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [phone, setPhone] = useState(user?.phone || '');
  const [ward, setWard] = useState(user?.ward || '');
  const [lang, setLang] = useState(user?.preferred_lang || 'en');

  // Email verification state
  const [emailOtp, setEmailOtp] = useState('');
  const [emailDemoOtp, setEmailDemoOtp] = useState<string | null>(null);
  const [emailSent, setEmailSent] = useState(false);
  const [emailBusy, setEmailBusy] = useState(false);

  // Phone verification state
  const [phoneOtp, setPhoneOtp] = useState('');
  const [phoneDemoOtp, setPhoneDemoOtp] = useState<string | null>(null);
  const [phoneSent, setPhoneSent] = useState(false);
  const [phoneBusy, setPhoneBusy] = useState(false);
  const [fbConfirm, setFbConfirm] = useState<ConfirmationResult | null>(null);

  const loadNotifs = () => {
    apiFetch<NotificationItem[]>('/api/notifications').then(setNotifs).catch(() => []);
  };
  useEffect(() => {
    loadNotifs();
    apiFetch<AuthConfig>('/api/auth/config').then(setAuthCfg).catch(() => null);
  }, []);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/api/auth/me', {
        method: 'PATCH',
        body: JSON.stringify({ full_name: fullName, phone, ward, preferred_lang: lang }),
      });
      await refreshUser();
      toast.push('Profile updated.', 'success');
    } catch (err: any) {
      toast.push(err.message || 'Could not save profile.', 'error');
    }
  };

  const sendEmailCode = async () => {
    setEmailBusy(true);
    setEmailDemoOtp(null);
    try {
      const res = await apiFetch<{ demo_otp: string | null; message: string }>('/api/auth/send-email-otp', {
        method: 'POST',
      });
      setEmailSent(true);
      setEmailDemoOtp(res.demo_otp);
      toast.push(res.message, 'info');
    } catch (err: any) {
      toast.push(err.message || 'Failed to send email code.', 'error');
    } finally {
      setEmailBusy(false);
    }
  };

  const verifyEmailCode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user?.email) return;
    setEmailBusy(true);
    try {
      await apiFetch('/api/auth/verify-email-otp', {
        method: 'POST',
        body: JSON.stringify({ email: user.email, code: emailOtp }),
      });
      await refreshUser();
      setEmailSent(false);
      setEmailOtp('');
      setEmailDemoOtp(null);
      toast.push('Email verified!', 'success');
    } catch (err: any) {
      toast.push(err.message || 'Invalid code.', 'error');
    } finally {
      setEmailBusy(false);
    }
  };

  const sendPhoneCode = async () => {
    setPhoneBusy(true);
    setPhoneDemoOtp(null);
    setFbConfirm(null);
    try {
      if (isFirebasePhoneConfigured && user?.phone) {
        const confirmation = await sendFirebasePhoneOtp(user.phone, 'voxora-recaptcha-profile');
        setFbConfirm(confirmation);
        setPhoneSent(true);
        toast.push('Real SMS OTP sent via Firebase!', 'success');
      } else {
        const res = await apiFetch<{ demo_otp: string | null; message: string }>('/api/auth/send-phone-otp', {
          method: 'POST',
        });
        setPhoneSent(true);
        setPhoneDemoOtp(res.demo_otp);
        toast.push(res.message, 'info');
      }
    } catch (err: any) {
      toast.push(err.message || 'Failed to send SMS code.', 'error');
    } finally {
      setPhoneBusy(false);
    }
  };

  const verifyPhoneCode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user?.phone) return;
    setPhoneBusy(true);
    try {
      if (isFirebasePhoneConfigured && fbConfirm) {
        const idToken = await confirmFirebasePhoneOtp(fbConfirm, phoneOtp);
        await apiFetch('/api/auth/verify-firebase-phone', {
          method: 'POST',
          body: JSON.stringify({ id_token: idToken }),
        });
        setFbConfirm(null);
      } else {
        await apiFetch('/api/auth/verify-phone-otp', {
          method: 'POST',
          body: JSON.stringify({ phone: user.phone, code: phoneOtp }),
        });
      }
      await refreshUser();
      setPhoneSent(false);
      setPhoneOtp('');
      setPhoneDemoOtp(null);
      toast.push('Phone number verified!', 'success');
    } catch (err: any) {
      toast.push(err.message || 'Invalid SMS code.', 'error');
    } finally {
      setPhoneBusy(false);
    }
  };

  const markAllRead = async () => {
    await apiFetch('/api/notifications/read-all', { method: 'POST' });
    loadNotifs();
  };

  return (
    <div className="max-w-4xl space-y-6">
      <h1 className="font-display text-[30px] font-semibold text-[#4A4A4A]">Profile & Notifications</h1>

      {/* Email & Phone Verification Card */}
      <div className="rounded-[12px] border border-[#CBCBCB] bg-white p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-[#6D8196]" />
            <h2 className="text-[18px] font-semibold text-[#4A4A4A]">Email & Phone Verification</h2>
          </div>
          {authCfg && (!authCfg.smtp_configured || (!authCfg.sms_configured && !authCfg.firebase_phone_configured)) && (
            <span className="text-[11px] px-2.5 py-1 rounded-full bg-orange-50 text-orange-800 border border-orange-200 font-medium">
              {!authCfg.smtp_configured && !authCfg.sms_configured && !authCfg.firebase_phone_configured
                ? 'Demo OTP Mode (SMTP & SMS not set in .env)'
                : !authCfg.smtp_configured
                ? 'Live SMS · Demo Email OTP'
                : 'Live Email · Demo SMS OTP'}
            </span>
          )}
          {authCfg?.smtp_configured && authCfg?.firebase_phone_configured && (
            <span className="text-[11px] px-2.5 py-1 rounded-full bg-emerald-50 text-[#15803D] border border-emerald-200 font-medium">
              Live Email (SMTP) · Live Phone (Firebase)
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Email Verification */}
          <div className="rounded-[10px] border border-[#CBCBCB] p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-[14px] font-medium text-[#4A4A4A]">
                <Mail className="w-4 h-4 text-[#6D8196]" />
                <span className="truncate">{user?.email}</span>
              </div>
              {user?.email_verified ? (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-[#15803D] border border-emerald-200 shrink-0">
                  <CheckCircle2 className="w-3 h-3" /> Verified
                </span>
              ) : (
                <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-orange-50 text-orange-800 border border-orange-200 shrink-0">
                  Unverified
                </span>
              )}
            </div>

            {!user?.email_verified && (
              <div className="space-y-2.5">
                {!emailSent ? (
                  <button
                    type="button"
                    disabled={emailBusy}
                    onClick={sendEmailCode}
                    className="w-full h-9 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[13px] font-medium hover:bg-[#363636] disabled:opacity-50"
                  >
                    {emailBusy ? 'Sending...' : 'Send Email Code'}
                  </button>
                ) : (
                  <form onSubmit={verifyEmailCode} className="space-y-2">
                    {emailDemoOtp && (
                      <div className="rounded-[8px] bg-orange-50 border border-orange-200 text-orange-900 px-3 py-2 text-[12px] flex items-center justify-between">
                        <span className="inline-flex items-center gap-1">
                          <Info className="w-3.5 h-3.5" /> Demo Code (no email sent):
                        </span>
                        <strong className="tracking-widest tabular-nums">{emailDemoOtp}</strong>
                      </div>
                    )}
                    <div className="flex gap-2">
                      <input
                        required
                        placeholder="6-digit code"
                        value={emailOtp}
                        onChange={(e) => setEmailOtp(e.target.value)}
                        className="flex-1 h-9 px-3 rounded-[8px] border border-[#CBCBCB] text-[13px] tabular-nums"
                      />
                      <button
                        type="submit"
                        disabled={emailBusy}
                        className="px-4 h-9 rounded-[8px] bg-[#15803D] text-white text-[13px] font-medium"
                      >
                        Verify
                      </button>
                    </div>
                  </form>
                )}
              </div>
            )}
          </div>

          {/* Phone Verification */}
          <div className="rounded-[10px] border border-[#CBCBCB] p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-[14px] font-medium text-[#4A4A4A]">
                <Phone className="w-4 h-4 text-[#6D8196]" />
                <span className="tabular-nums">{user?.phone || 'No phone saved'}</span>
              </div>
              {user?.phone_verified ? (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-[#15803D] border border-emerald-200 shrink-0">
                  <CheckCircle2 className="w-3 h-3" /> Verified
                </span>
              ) : (
                <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-orange-50 text-orange-800 border border-orange-200 shrink-0">
                  Unverified
                </span>
              )}
            </div>

            {!user?.phone_verified && (
              <div className="space-y-2.5">
                {!phoneSent ? (
                  <button
                    type="button"
                    disabled={phoneBusy || !user?.phone}
                    onClick={sendPhoneCode}
                    className="w-full h-9 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[13px] font-medium hover:bg-[#363636] disabled:opacity-50"
                  >
                    {phoneBusy ? 'Sending...' : 'Send SMS Code'}
                  </button>
                ) : (
                  <form onSubmit={verifyPhoneCode} className="space-y-2">
                    {phoneDemoOtp && (
                      <div className="rounded-[8px] bg-orange-50 border border-orange-200 text-orange-900 px-3 py-2 text-[12px] flex items-center justify-between">
                        <span className="inline-flex items-center gap-1">
                          <Info className="w-3.5 h-3.5" /> Demo Code (no SMS sent):
                        </span>
                        <strong className="tracking-widest tabular-nums">{phoneDemoOtp}</strong>
                      </div>
                    )}
                    <div className="flex gap-2">
                      <input
                        required
                        placeholder="6-digit SMS code"
                        value={phoneOtp}
                        onChange={(e) => setPhoneOtp(e.target.value)}
                        className="flex-1 h-9 px-3 rounded-[8px] border border-[#CBCBCB] text-[13px] tabular-nums"
                      />
                      <button
                        type="submit"
                        disabled={phoneBusy}
                        className="px-4 h-9 rounded-[8px] bg-[#15803D] text-white text-[13px] font-medium"
                      >
                        Verify
                      </button>
                    </div>
                  </form>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      <form onSubmit={save} className="rounded-[12px] border border-[#CBCBCB] bg-white p-6 space-y-4 max-w-[680px]">
        <h2 className="text-[16px] font-semibold text-[#4A4A4A]">Account Details</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Full Name" className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] text-[14px]" />
          <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Phone (10 digits)" className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] text-[14px]" />
          <input value={ward} onChange={(e) => setWard(e.target.value)} placeholder="Gram Panchayat / Ward" className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] text-[14px]" />
          <select value={lang} onChange={(e) => setLang(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#CBCBCB] bg-white text-[14px]">
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </select>
        </div>
        <button type="submit" className="px-4 h-10 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[14px] font-medium hover:bg-[#363636]">
          Save Changes
        </button>
      </form>

      <div className="rounded-[12px] border border-[#CBCBCB] bg-white p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-[16px] font-semibold text-[#4A4A4A]">Notifications</h2>
          <button onClick={markAllRead} className="text-[13px] text-[#6D8196] font-medium hover:underline">
            Mark all read
          </button>
        </div>
        <div className="divide-y divide-[#CBCBCB]">
          {notifs.length === 0 ? (
            <p className="text-[13px] text-[#6E6E6E] py-4">No notifications yet.</p>
          ) : (
            notifs.map((n) => (
              <div key={n.id} className={`py-3 ${n.is_read ? 'opacity-70' : ''}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[14px] font-medium text-[#4A4A4A]">
                    {n.title}
                    {n.channel !== 'in_app' && (
                      <span className="ml-2 text-[12px] px-2 py-0.5 rounded-full bg-orange-50 text-orange-800">
                        {n.channel.replace('_', ' ')}
                      </span>
                    )}
                  </span>
                  <span className="text-[12px] text-[#6E6E6E] tabular-nums">{formatDateTime(n.created_at)}</span>
                </div>
                <p className="text-[13px] text-[#6E6E6E] mt-0.5">{n.message}</p>
              </div>
            ))
          )}
        </div>
      </div>
      <div id="voxora-recaptcha-profile" />
    </div>
  );
};
