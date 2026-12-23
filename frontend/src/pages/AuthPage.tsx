import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Building2, CheckCircle2, Eye, EyeOff, Info, Mail, Phone, ShieldCheck, Users } from 'lucide-react';
import { apiFetch, setToken } from '../api';
import { Logo } from '../components/Logo';
import { AccessibilityBar, useToast } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { INDIAN_STATES, type Department, type TokenResponse } from '../types';
import { getDistrictSuggestions, getWardSuggestions } from '../data/indiaLocations';
import {
  confirmFirebasePhoneOtp,
  isFirebasePhoneConfigured,
  sendFirebasePhoneOtp,
  type ConfirmationResult,
} from '../firebase';

export const AuthPage: React.FC = () => {
  const { login, officerLogin, register, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const toast = useToast();

  const paramPortal = searchParams.get('portal');
  const [portal, setPortal] = useState<'citizen' | 'government' | null>(
    paramPortal === 'citizen' || paramPortal === 'government' ? paramPortal : null
  );
  const [tab, setTab] = useState<'login' | 'register' | 'forgot'>('login');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [officerIdInput, setOfficerIdInput] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fullName, setFullName] = useState('');
  const [stateVal, setStateVal] = useState('');
  const [district, setDistrict] = useState('');
  const [gramPanchayat, setGramPanchayat] = useState('');
  const [deptList, setDeptList] = useState<Department[]>([]);
  const [govDeptId, setGovDeptId] = useState<number | ''>('');
  const [demoOtp, setDemoOtp] = useState<string | null>(null);
  const [otpInput, setOtpInput] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [verifyStep, setVerifyStep] = useState(
    () => window.sessionStorage.getItem('voxora_verify_pending') === '1'
  );
  const [emailDeliveryMode, setEmailDeliveryMode] = useState<string>('');
  const [emailOtpInput, setEmailOtpInput] = useState('');
  const [emailVerified, setEmailVerified] = useState(false);
  const [preEmailSent, setPreEmailSent] = useState(false);
  const [preEmailDemoOtp, setPreEmailDemoOtp] = useState<string | null>(null);
  const [preEmailBusy, setPreEmailBusy] = useState(false);
  const [phoneOtpInput, setPhoneOtpInput] = useState('');
  const [phoneDemoOtp, setPhoneDemoOtp] = useState<string | null>(null);
  const [phoneSent, setPhoneSent] = useState(false);
  const [phoneVerified, setPhoneVerified] = useState(false);
  const [prePhoneBusy, setPrePhoneBusy] = useState(false);
  const [fbConfirm, setFbConfirm] = useState<ConfirmationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [emailError, setEmailError] = useState('');

  useEffect(() => {
    const p = searchParams.get('portal');
    if (p === 'citizen' || p === 'government') {
      setPortal(p);
      setError('');
    } else {
      setPortal(null);
    }
  }, [searchParams]);

  const choosePortal = (p: 'citizen' | 'government' | null) => {
    window.sessionStorage.removeItem('voxora_verify_pending');
    setVerifyStep(false);
    setError('');
    setDemoOtp(null);
    setTab('login');
    if (p) {
      setPortal(p);
      setSearchParams({ portal: p });
    } else {
      setPortal(null);
      setSearchParams({});
    }
  };

  useEffect(() => {
    apiFetch<Department[]>('/api/public/departments').then((list) => {
      setDeptList(list);
      if (list.length > 0) setGovDeptId(list[0].id);
    }).catch(() => []);
  }, []);

  const redirectAfter = (role: string, deptSlug?: string | null) => {
    if (role === 'citizen') navigate('/citizen');
    else if (role === 'super_admin') navigate('/gov/admin');
    else if (deptSlug) navigate(`/gov/dept/${deptSlug}`);
    else navigate('/gov');
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (portal === 'government') {
      if (!officerIdInput.trim()) {
        setError('Please enter your Officer ID.');
        return;
      }
      if (!password) {
        setError('Please enter your password.');
        return;
      }
    } else {
      if (!email.trim()) {
        setError('Please enter your email or phone number.');
        return;
      }
      if (!password) {
        setError('Please enter your password.');
        return;
      }
    }
    setBusy(true);
    try {
      if (portal === 'government') {
        const { user, redirectPath } = await officerLogin(officerIdInput, password);
        toast.push(
          `Signed in: ${user.full_name} (${user.officer_id || user.role})`,
          'success'
        );
        navigate(redirectPath);
      } else {
        const user = await login(email, password);
        toast.push(`Signed in as ${user.full_name}`, 'success');
        redirectAfter(user.role, user.department_slug);
      }
    } catch (err: any) {
      setError(err.message || 'Sign in failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (portal === 'government') {
        if (!govDeptId) {
          setError('Please select your department.');
          setBusy(false);
          return;
        }
        const res = await apiFetch<TokenResponse>('/api/auth/register-gov', {
          method: 'POST',
          body: JSON.stringify({
            full_name: fullName,
            email,
            password,
            department_id: Number(govDeptId),
            state: stateVal,
            district,
            ward: gramPanchayat,
          }),
        });
        setToken(res.access_token);
        await refreshUser();
        toast.push(
          `Account created! Your Officer ID is ${res.user.officer_id || 'assigned'}.`,
          'success'
        );
        navigate(res.redirect_path || (res.user.department_slug ? `/gov/dept/${res.user.department_slug}` : '/gov'));
        return;
      }

      const pwRules = [
        password.length >= 8,
        /[A-Z]/.test(password),
        /[a-z]/.test(password),
        /\d/.test(password),
        /[^A-Za-z0-9]/.test(password),
      ];
      if (!pwRules.every(Boolean)) {
        setError('Please create a strong password meeting all requirements below.');
        setBusy(false);
        return;
      }
      const phoneDigits = phone.replace(/\D/g, '');
      if (phoneDigits.length !== 10) {
        setError('Please enter a valid 10-digit phone number.');
        setBusy(false);
        return;
      }

      if (!stateVal) {
        setError('Please select your state.');
        setBusy(false);
        return;
      }

      if (emailVerified && phoneVerified) {
        window.sessionStorage.removeItem('voxora_verify_pending');
        await register({
          full_name: fullName,
          email,
          phone: phoneDigits,
          password,
          state: stateVal,
          district,
          ward: gramPanchayat,
        });
        toast.push('Account created and verified! Welcome to VOXORA.', 'success');
        navigate('/citizen');
        return;
      }

      window.sessionStorage.setItem('voxora_verify_pending', '1');
      const res = await register({
        full_name: fullName,
        email,
        phone: phoneDigits,
        password,
        state: stateVal,
        district,
        ward: gramPanchayat,
      });
      setEmailDeliveryMode(res.otp_delivery_mode || 'demo_banner');
      setDemoOtp(res.demo_otp || null);
      if (res.user.email_verified) setEmailVerified(true);
      if (res.user.phone_verified) setPhoneVerified(true);
      setVerifyStep(true);
      toast.push(
        res.otp_delivery_mode === 'smtp_email'
          ? `Account created! Verification code sent to ${email}.`
          : 'Account created! Verify your email and phone below.',
        'success'
      );
    } catch (err: any) {
      setError(err.message || 'Registration failed.');
    } finally {
      setBusy(false);
    }
  };

  const handlePreSendEmailOtp = async () => {
    const cleaned = email.trim().toLowerCase();
    const emailPattern = /^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$/;
    if (!emailPattern.test(cleaned) || cleaned.includes('..')) {
      setEmailError('Please enter a valid email address first.');
      return;
    }
    const majorDomains = [
      'gmail.com',
      'yahoo.com',
      'yahoo.in',
      'outlook.com',
      'hotmail.com',
      'live.com',
      'icloud.com',
      'rediffmail.com',
      'protonmail.com',
      'proton.me',
      'zoho.com',
      'aol.com',
      'msn.com',
    ];
    const allowedVariants = new Set(['yahoo.co.in', 'hotmail.co.in', 'outlook.in', 'live.in', 'googlemail.com']);
    const damerauDist = (a: string, b: string): number => {
      const dp: number[][] = Array.from({ length: a.length + 1 }, () => Array(b.length + 1).fill(0));
      for (let i = 0; i <= a.length; i++) dp[i][0] = i;
      for (let j = 0; j <= b.length; j++) dp[0][j] = j;
      for (let i = 1; i <= a.length; i++) {
        for (let j = 1; j <= b.length; j++) {
          const cost = a[i - 1] === b[j - 1] ? 0 : 1;
          dp[i][j] = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost);
          if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
            dp[i][j] = Math.min(dp[i][j], dp[i - 2][j - 2] + 1);
          }
        }
      }
      return dp[a.length][b.length];
    };
    const collapse = (s: string) => s.replace(/(.)\1+/g, '$1');
    const domain = cleaned.split('@')[1];
    const stem = domain.split('.')[0];
    const cStem = collapse(stem);
    if (!majorDomains.includes(domain) && !allowedVariants.has(domain)) {
      const match = majorDomains.find((real) => {
        const rStem = real.split('.')[0];
        const crStem = collapse(rStem);
        return (
          stem === rStem ||
          damerauDist(domain, real) <= 2 ||
          (stem.length >= 3 && damerauDist(cStem, crStem) <= 1)
        );
      });
      if (match) {
        setEmailError(`Invalid email domain '@${domain}'. Did you mean '@${match}'?`);
        return;
      }
    }
    setPreEmailBusy(true);
    setError('');
    setEmailError('');
    setPreEmailDemoOtp(null);
    try {
      const res = await apiFetch<{ delivery_mode: string; demo_otp: string | null; message: string }>(
        '/api/auth/pre-register/send-email-otp',
        { method: 'POST', body: JSON.stringify({ email: email.trim() }) }
      );
      setPreEmailSent(true);
      setEmailDeliveryMode(res.delivery_mode);
      setPreEmailDemoOtp(res.demo_otp);
      toast.push(res.message, 'info');
    } catch (err: any) {
      setEmailError(err.message || 'Could not send email OTP.');
    } finally {
      setPreEmailBusy(false);
    }
  };

  const handlePreVerifyEmailOtp = async () => {
    if (!emailOtpInput.trim()) {
      setError('Please enter the 6-digit email OTP.');
      return;
    }
    setPreEmailBusy(true);
    setError('');
    try {
      await apiFetch('/api/auth/pre-register/verify-email-otp', {
        method: 'POST',
        body: JSON.stringify({ email: email.trim(), code: emailOtpInput.trim() }),
      });
      setEmailVerified(true);
      setPreEmailSent(false);
      setPreEmailDemoOtp(null);
      toast.push('Email verified!', 'success');
    } catch (err: any) {
      setError(err.message || 'Invalid email OTP.');
    } finally {
      setPreEmailBusy(false);
    }
  };

  const handlePreSendPhoneOtp = async () => {
    const digits = phone.replace(/\D/g, '');
    if (digits.length !== 10) {
      setError('Please enter a valid 10-digit phone number first.');
      return;
    }
    setPrePhoneBusy(true);
    setError('');
    setPhoneDemoOtp(null);
    setFbConfirm(null);
    try {
      if (isFirebasePhoneConfigured) {
        const confirmation = await sendFirebasePhoneOtp(digits, 'voxora-recaptcha-auth');
        setFbConfirm(confirmation);
        setPhoneSent(true);
        toast.push('Real SMS OTP sent via Firebase!', 'success');
      } else {
        const res = await apiFetch<{ demo_otp: string | null; message: string }>(
          '/api/auth/pre-register/send-phone-otp',
          { method: 'POST', body: JSON.stringify({ phone: digits }) }
        );
        setPhoneSent(true);
        setPhoneDemoOtp(res.demo_otp);
        toast.push(res.message, 'info');
      }
    } catch (err: any) {
      setError(err.message || 'Could not send SMS OTP.');
    } finally {
      setPrePhoneBusy(false);
    }
  };

  const handlePreVerifyPhoneOtp = async () => {
    if (!phoneOtpInput.trim()) {
      setError('Please enter the 6-digit SMS OTP.');
      return;
    }
    setPrePhoneBusy(true);
    setError('');
    try {
      if (isFirebasePhoneConfigured && fbConfirm) {
        const idToken = await confirmFirebasePhoneOtp(fbConfirm, phoneOtpInput.trim());
        await apiFetch('/api/auth/pre-register/verify-firebase-phone', {
          method: 'POST',
          body: JSON.stringify({ id_token: idToken }),
        });
        setFbConfirm(null);
      } else {
        await apiFetch('/api/auth/pre-register/verify-phone-otp', {
          method: 'POST',
          body: JSON.stringify({ phone: phone.replace(/\D/g, ''), code: phoneOtpInput.trim() }),
        });
      }
      setPhoneVerified(true);
      setPhoneSent(false);
      setPhoneDemoOtp(null);
      toast.push('Phone number verified!', 'success');
    } catch (err: any) {
      setError(err.message || 'Invalid SMS OTP.');
    } finally {
      setPrePhoneBusy(false);
    }
  };

  const finishVerification = async () => {
    window.sessionStorage.removeItem('voxora_verify_pending');
    setVerifyStep(false);
    await refreshUser();
    navigate('/citizen');
  };

  const handleVerifyEmailCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await apiFetch('/api/auth/verify-email-otp', {
        method: 'POST',
        body: JSON.stringify({ email, code: emailOtpInput }),
      });
      setEmailVerified(true);
      setDemoOtp(null);
      await refreshUser();
      toast.push('Email verified!', 'success');
    } catch (err: any) {
      setError(err.message || 'Invalid email verification code.');
    } finally {
      setBusy(false);
    }
  };

  const handleResendEmailCode = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch<{ delivery_mode: string; demo_otp: string | null; message: string }>(
        '/api/auth/send-email-otp',
        { method: 'POST' }
      );
      setEmailDeliveryMode(res.delivery_mode);
      setDemoOtp(res.demo_otp);
      toast.push(res.message, 'info');
    } catch (err: any) {
      setError(err.message || 'Could not resend email code.');
    } finally {
      setBusy(false);
    }
  };

  const handleSendPhoneCode = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch<{ demo_otp: string | null; message: string }>(
        '/api/auth/send-phone-otp',
        { method: 'POST' }
      );
      setPhoneSent(true);
      setPhoneDemoOtp(res.demo_otp);
      toast.push(res.message, 'info');
    } catch (err: any) {
      setError(err.message || 'Could not send SMS code.');
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyPhoneCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await apiFetch('/api/auth/verify-phone-otp', {
        method: 'POST',
        body: JSON.stringify({ phone, code: phoneOtpInput }),
      });
      setPhoneVerified(true);
      setPhoneDemoOtp(null);
      await refreshUser();
      toast.push('Phone number verified!', 'success');
    } catch (err: any) {
      setError(err.message || 'Invalid SMS verification code.');
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch('/api/auth/verify-otp', {
        method: 'POST',
        body: JSON.stringify({ email, code: otpInput }),
      });
      toast.push('Email verified!', 'success');
      navigate('/citizen');
    } catch (err: any) {
      setError(err.message || 'Invalid OTP.');
    } finally {
      setBusy(false);
    }
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch<any>('/api/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });
      setDemoOtp(res.demo_otp || null);
      toast.push(res.message, 'info');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await apiFetch('/api/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({ email, code: otpInput, new_password: newPassword }),
      });
      toast.push('Password updated. Please sign in.', 'success');
      setDemoOtp(null);
      setTab('login');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FFFFE3] flex flex-col">
      <header className="vxr-topbar bg-[#6D8196] border-b border-[#596B7E]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
          <Logo dark />
          <AccessibilityBar />
        </div>
      </header>

      <main className="flex-1 flex flex-col justify-center py-10 px-4 sm:px-6">
        {!portal ? (
          /* Step 1: Bold Premium VOXORA Wordmark + 3-Portal Selection Screen */
          <div className="max-w-5xl w-full mx-auto space-y-12">
            <div className="text-center space-y-3">
              <h1 className="font-display text-[56px] sm:text-[84px] md:text-[96px] font-bold tracking-[0.12em] text-[#4A4A4A] leading-none uppercase select-none">
                VOX<span className="vxr-highlight">ORA</span>
              </h1>
              <p className="text-[15px] sm:text-[17px] tracking-[0.04em] text-[#4A4A4A] font-medium">
                Every Voice Deserves to Be Heard.
              </p>
              <div className="w-16 h-[3px] vxr-accent-bar mx-auto rounded-full mt-2" />
              <p className="text-[13px] text-[#6E6E6E] pt-2">
                Select your portal to continue
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 max-w-3xl mx-auto">
              <button
                type="button"
                onClick={() => choosePortal('citizen')}
                className="vxr-card-interactive group rounded-[16px] border border-[#CBCBCB] bg-white p-8 text-left hover:border-[#6D8196] flex flex-col gap-4"
              >
                <div className="w-12 h-12 rounded-[12px] flex items-center justify-center bg-emerald-50 text-[#15803D] transition-transform duration-200 group-hover:scale-105">
                  <Users className="w-6 h-6" strokeWidth={1.75} />
                </div>
                <div className="space-y-1.5 flex-1">
                  <h2 className="font-display text-[24px] font-semibold text-[#4A4A4A]">Citizen</h2>
                  <p className="text-[14px] text-[#6E6E6E] leading-relaxed">
                    Report public issues by photo, video, voice, or text and get instant updates when solved.
                  </p>
                </div>
                <div className="inline-flex items-center gap-1.5 text-[14px] font-medium text-[#15803D]">
                  Continue as Citizen
                  <ArrowRight className="w-4 h-4 transition-transform group-hover:translate-x-1" />
                </div>
              </button>

              <button
                type="button"
                onClick={() => choosePortal('government')}
                className="vxr-card-interactive group rounded-[16px] border border-[#4A4A4A] bg-[#4A4A4A] text-[#FFFFE3] p-8 text-left hover:border-[#6D8196] flex flex-col gap-4"
              >
                <div className="w-12 h-12 rounded-[12px] flex items-center justify-center bg-[#FFFFE3]/15 text-[#FFFFE3] transition-transform duration-200 group-hover:scale-105">
                  <Building2 className="w-6 h-6" strokeWidth={1.75} />
                </div>
                <div className="space-y-1.5 flex-1">
                  <h2 className="font-display text-[24px] font-semibold text-[#FFFFE3]">Government</h2>
                  <p className="text-[14px] text-[#FFFFE3]/80 leading-relaxed">
                    View all departments, solve AI-prioritized urgency queues, and update complaint status.
                  </p>
                </div>
                <div className="inline-flex items-center gap-1.5 text-[14px] font-medium text-[#FFFFE3]">
                  Officer ID Sign In
                  <ArrowRight className="w-4 h-4 transition-transform group-hover:translate-x-1" />
                </div>
              </button>
            </div>
          </div>
        ) : (
        /* Step 2: Dedicated Login / Department Logins for Selected Portal */
        <div className="max-w-lg w-full mx-auto space-y-6">
          <div className="text-center space-y-2">
            <h1 className="font-display text-[32px] sm:text-[38px] font-semibold text-[#4A4A4A] tracking-tight leading-tight">
              {portal === 'citizen' ? (
                <>Citizen <span className="vxr-highlight">Sign In</span> or Register</>
              ) : (
                <>Government <span className="vxr-highlight">Officer</span> Sign In</>
              )}
            </h1>
            <p className="text-[14px] text-[#6E6E6E] max-w-md mx-auto">
              {portal === 'citizen'
                ? 'Sign in with your account or create a new citizen account.'
                : 'Sign in with your Officer ID — you will be directed to your department automatically.'}
            </p>
          </div>

        <div className="max-w-md mx-auto space-y-5">
          {/* Auth Form */}
          <div className="vxr-card-interactive rounded-[16px] border border-[#CBCBCB] bg-white p-7 space-y-5 shadow-[0_6px_24px_rgba(74,74,74,0.06)]">
            {portal === 'citizen' && tab !== 'forgot' && !verifyStep && (
            <div className="flex gap-1 p-1 rounded-[8px] bg-[#F8FAFC] border border-[#E2E8F0]">
              {([['login', 'Sign In'], ['register', 'Register']] as const).map(([k, lbl]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => {
                    setTab(k);
                    setError('');
                    setEmailError('');
                    setDemoOtp(null);
                  }}
                  className={`flex-1 h-9 rounded-[6px] text-[13px] font-medium transition ${
                    tab === k ? 'bg-white text-[#0B1F3A] border border-[#E2E8F0]' : 'text-slate-500'
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
            )}

            {error && (
              <div className="rounded-[8px] border border-red-200 bg-red-50 text-red-900 px-3.5 py-2.5 text-[13px]">
                {error}
              </div>
            )}

            {demoOtp && !verifyStep && (
              <div className="rounded-[8px] border border-orange-200 bg-orange-50 text-orange-900 px-3.5 py-2.5 text-[13px] space-y-1">
                <div className="flex items-center gap-1.5 font-medium">
                  <Info className="w-4 h-4 text-[#EA580C]" /> Demo OTP (No real SMS/email sent)
                </div>
                <div className="text-[18px] font-semibold tracking-widest tabular-nums">{demoOtp}</div>
              </div>
            )}

            {tab === 'login' && (
              <form onSubmit={handleLogin} noValidate className="space-y-4">
                {portal === 'government' ? (
                  <div>
                    <label className="block text-[13px] font-medium text-[#0B1F3A] mb-1">Officer ID</label>
                    <input
                      required
                      type="text"
                      autoComplete="username"
                      placeholder="e.g. WTR-OFF-01"
                      value={officerIdInput}
                      onChange={(e) => setOfficerIdInput(e.target.value.toUpperCase())}
                      className="w-full h-11 px-3.5 rounded-[8px] border border-[#E2E8F0] text-[14px] font-mono tracking-wide uppercase"
                    />
                  </div>
                ) : (
                  <div>
                    <label className="block text-[13px] font-medium text-[#0B1F3A] mb-1">Email or Phone Number</label>
                    <input
                      required
                      type="text"
                      autoComplete="username"
                      placeholder="name@example.com or 10-digit phone"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full h-11 px-3.5 rounded-[8px] border border-[#E2E8F0] text-[14px]"
                    />
                  </div>
                )}
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-[13px] font-medium text-[#0B1F3A]">Password</label>
                    {portal === 'citizen' && (
                      <button
                        type="button"
                        onClick={() => {
                          setTab('forgot');
                          setError('');
                          setDemoOtp(null);
                        }}
                        className="text-[12px] font-medium text-[#1D4ED8] hover:underline"
                      >
                        Forgot password?
                      </button>
                    )}
                  </div>
                  <div className="relative">
                    <input
                      required
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="current-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full h-11 pl-3.5 pr-11 rounded-[8px] border border-[#E2E8F0] text-[14px]"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      title={showPassword ? 'Hide password' : 'Show password'}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-slate-500 hover:text-[#0B1F3A] transition"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                <button
                  disabled={busy}
                  type="submit"
                  className={`w-full h-11 rounded-[8px] text-white text-[14px] font-medium disabled:opacity-50 ${
                    portal === 'government' ? 'bg-[#0F172A] hover:bg-slate-800' : 'bg-[#1D4ED8] hover:bg-blue-800'
                  }`}
                >
                  {busy ? 'Authenticating...' : portal === 'government' ? 'Sign In with Officer ID' : 'Sign In'}
                </button>
                {portal === 'government' && (
                  <p className="flex items-start gap-2 text-[12px] text-slate-500 pt-1">
                    <ShieldCheck className="w-4 h-4 text-[#1D4ED8] shrink-0 mt-0.5" />
                    <span>
                      Database-verified Officer ID, role, and department. You are redirected automatically without selecting a department.
                    </span>
                  </p>
                )}
              </form>
            )}

            {tab === 'register' && !verifyStep && (
              <form onSubmit={handleRegister} className="space-y-3.5">
                <input required placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full h-11 px-3.5 rounded-[8px] border border-[#E2E8F0] text-[14px]" />
                {/* Email Address + Inline Verify */}
                <div className="space-y-2">
                  <div className="flex gap-2">
                    <input
                      required
                      type="email"
                      placeholder="Email Address"
                      value={email}
                      onChange={(e) => {
                        setEmail(e.target.value);
                        setEmailVerified(false);
                        setPreEmailSent(false);
                        setEmailOtpInput('');
                        setEmailError('');
                      }}
                      className={`flex-1 min-w-0 h-11 px-3.5 rounded-[8px] border text-[14px] ${
                        emailError ? 'border-red-400' : 'border-[#E2E8F0]'
                      }`}
                    />
                    {emailVerified ? (
                      <span className="inline-flex items-center gap-1 px-3 h-11 rounded-[8px] bg-emerald-50 text-[#15803D] border border-emerald-200 text-[12px] font-medium shrink-0">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Verified
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={preEmailBusy}
                        onClick={handlePreSendEmailOtp}
                        className="px-4 h-11 rounded-[8px] border border-[#6D8196] bg-white text-[#4A4A4A] text-[13px] font-medium hover:bg-[#4A4A4A] hover:text-[#FFFFE3] transition shrink-0 disabled:opacity-50"
                      >
                        {preEmailBusy ? '...' : preEmailSent ? 'Resend' : 'Verify'}
                      </button>
                    )}
                  </div>
                  {emailError && (
                    <p className="text-[12px] font-medium text-[#B91C1C] bg-red-50 border border-red-200 rounded-[6px] px-2.5 py-1.5">
                      {emailError}
                    </p>
                  )}
                  {preEmailSent && !emailVerified && (
                    <div className="space-y-1.5 rounded-[8px] bg-[#F4F4DF] border border-[#CBCBCB] p-2.5">
                      {emailDeliveryMode === 'smtp_email' ? (
                        <p className="text-[11px] text-[#15803D]">
                          6-digit code sent to your email inbox (check Spam too).
                        </p>
                      ) : preEmailDemoOtp ? (
                        <div className="text-[11px] text-orange-900 flex items-center justify-between">
                          <span>Demo Email OTP:</span>
                          <strong className="tracking-widest tabular-nums">{preEmailDemoOtp}</strong>
                        </div>
                      ) : null}
                      <div className="flex gap-2">
                        <input
                          placeholder="Enter 6-digit email OTP"
                          value={emailOtpInput}
                          onChange={(e) => setEmailOtpInput(e.target.value)}
                          className="flex-1 h-9 px-3 rounded-[6px] border border-[#CBCBCB] text-[13px] tabular-nums"
                        />
                        <button
                          type="button"
                          disabled={preEmailBusy}
                          onClick={handlePreVerifyEmailOtp}
                          className="px-3.5 h-9 rounded-[6px] bg-[#15803D] text-white text-[12px] font-medium hover:bg-emerald-800 disabled:opacity-50"
                        >
                          Confirm
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Phone Number + Inline Verify */}
                <div className="space-y-2">
                  <div className="flex gap-2">
                    <input
                      required
                      type="tel"
                      inputMode="numeric"
                      maxLength={10}
                      placeholder="Phone Number (10 digits)"
                      value={phone}
                      onChange={(e) => {
                        setPhone(e.target.value.replace(/\D/g, '').slice(0, 10));
                        setPhoneVerified(false);
                        setPhoneSent(false);
                        setPhoneOtpInput('');
                      }}
                      className="flex-1 min-w-0 h-11 px-3.5 rounded-[8px] border border-[#E2E8F0] text-[14px] tabular-nums"
                    />
                    {phoneVerified ? (
                      <span className="inline-flex items-center gap-1 px-3 h-11 rounded-[8px] bg-emerald-50 text-[#15803D] border border-emerald-200 text-[12px] font-medium shrink-0">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Verified
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={prePhoneBusy}
                        onClick={handlePreSendPhoneOtp}
                        className="px-4 h-11 rounded-[8px] border border-[#6D8196] bg-white text-[#4A4A4A] text-[13px] font-medium hover:bg-[#4A4A4A] hover:text-[#FFFFE3] transition shrink-0 disabled:opacity-50"
                      >
                        {prePhoneBusy ? '...' : phoneSent ? 'Resend' : 'Verify'}
                      </button>
                    )}
                  </div>
                  {phoneSent && !phoneVerified && (
                    <div className="space-y-1.5 rounded-[8px] bg-[#F4F4DF] border border-[#CBCBCB] p-2.5">
                      {phoneDemoOtp ? (
                        <div className="text-[11px] text-orange-900 flex items-center justify-between">
                          <span>Demo SMS OTP (Twilio not set):</span>
                          <strong className="tracking-widest tabular-nums">{phoneDemoOtp}</strong>
                        </div>
                      ) : (
                        <p className="text-[11px] text-[#15803D]">6-digit code sent via SMS.</p>
                      )}
                      <div className="flex gap-2">
                        <input
                          placeholder="Enter 6-digit SMS OTP"
                          value={phoneOtpInput}
                          onChange={(e) => setPhoneOtpInput(e.target.value)}
                          className="flex-1 h-9 px-3 rounded-[6px] border border-[#CBCBCB] text-[13px] tabular-nums"
                        />
                        <button
                          type="button"
                          disabled={prePhoneBusy}
                          onClick={handlePreVerifyPhoneOtp}
                          className="px-3.5 h-9 rounded-[6px] bg-[#15803D] text-white text-[12px] font-medium hover:bg-emerald-800 disabled:opacity-50"
                        >
                          Confirm
                        </button>
                      </div>
                    </div>
                  )}
                </div>
                <div>
                  <div className="relative">
                    <input
                      required
                      type={showPassword ? 'text' : 'password'}
                      placeholder="Create Strong Password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full h-11 pl-3.5 pr-11 rounded-[8px] border border-[#E2E8F0] text-[14px]"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      title={showPassword ? 'Hide password' : 'Show password'}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-slate-500 hover:text-[#0B1F3A] transition"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <ul className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1 text-[12px]">
                    {([
                      ['At least 8 characters', password.length >= 8],
                      ['1 uppercase letter (A–Z)', /[A-Z]/.test(password)],
                      ['1 lowercase letter (a–z)', /[a-z]/.test(password)],
                      ['1 number (0–9)', /\d/.test(password)],
                      ['1 special character (!@#$...)', /[^A-Za-z0-9]/.test(password)],
                    ] as const).map(([label, ok]) => (
                      <li key={label} className={ok ? 'text-[#15803D]' : 'text-slate-500'}>
                        {ok ? '✓ ' : '• '}{label}
                      </li>
                    ))}
                  </ul>
                </div>
                <select
                  required
                  value={stateVal}
                  onChange={(e) => {
                    setStateVal(e.target.value);
                    setDistrict('');
                    setGramPanchayat('');
                  }}
                  className={`w-full h-11 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px] ${
                    !stateVal ? 'text-[#6E6E6E]' : ''
                  }`}
                >
                  <option value="">Select State</option>
                  {INDIAN_STATES.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <input
                      required
                      list="vxr-district-options"
                      disabled={!stateVal}
                      placeholder={stateVal ? 'Select or type District' : 'Select state first'}
                      value={district}
                      onChange={(e) => {
                        setDistrict(e.target.value);
                        setGramPanchayat('');
                      }}
                      className="w-full h-11 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px] disabled:opacity-60"
                    />
                    <datalist id="vxr-district-options">
                      {getDistrictSuggestions(stateVal).map((d) => (
                        <option key={d} value={d} />
                      ))}
                    </datalist>
                  </div>
                  <div>
                    <input
                      required
                      list="vxr-ward-options"
                      disabled={!district.trim()}
                      placeholder={district.trim() ? 'Select or type Ward / GP' : 'Select district first'}
                      value={gramPanchayat}
                      onChange={(e) => setGramPanchayat(e.target.value)}
                      className="w-full h-11 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px] disabled:opacity-60"
                    />
                    <datalist id="vxr-ward-options">
                      {getWardSuggestions(district).map((w) => (
                        <option key={w} value={w} />
                      ))}
                    </datalist>
                  </div>
                </div>
                <button disabled={busy} type="submit" className="w-full h-11 rounded-[8px] bg-[#1D4ED8] text-white text-[14px] font-medium hover:bg-blue-800 disabled:opacity-50">
                  {busy ? 'Creating account...' : 'Create Citizen Account'}
                </button>
              </form>
            )}

            {tab === 'register' && verifyStep && (
              <div className="space-y-4">
                <div className="text-center space-y-1">
                  <h2 className="font-display text-[20px] font-semibold text-[#4A4A4A]">Verify Email & Phone</h2>
                  <p className="text-[12px] text-[#6E6E6E]">
                    Confirm your email and phone number to complete registration.
                  </p>
                </div>

                {/* Email OTP Block */}
                <div className="rounded-[10px] border border-[#CBCBCB] p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[#4A4A4A] truncate">
                      <Mail className="w-4 h-4 text-[#6D8196] shrink-0" />
                      <span className="truncate">{email || 'Email'}</span>
                    </span>
                    {emailVerified ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-[#15803D] border border-emerald-200 shrink-0">
                        <CheckCircle2 className="w-3 h-3" /> Verified
                      </span>
                    ) : (
                      <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-orange-50 text-orange-800 border border-orange-200 shrink-0">
                        Pending
                      </span>
                    )}
                  </div>

                  {!emailVerified && (
                    <form onSubmit={handleVerifyEmailCode} className="space-y-2">
                      {emailDeliveryMode === 'smtp_email' ? (
                        <p className="text-[12px] text-[#15803D]">
                          6-digit verification code sent to your inbox (check Spam too).
                        </p>
                      ) : demoOtp ? (
                        <div className="rounded-[6px] bg-orange-50 border border-orange-200 text-orange-900 px-2.5 py-1.5 text-[12px] flex items-center justify-between">
                          <span>Demo Email OTP:</span>
                          <strong className="tracking-widest tabular-nums">{demoOtp}</strong>
                        </div>
                      ) : null}
                      <div className="flex gap-2">
                        <input
                          required
                          placeholder="6-digit email OTP"
                          value={emailOtpInput}
                          onChange={(e) => setEmailOtpInput(e.target.value)}
                          className="flex-1 h-10 px-3 rounded-[8px] border border-[#CBCBCB] text-[13px] tabular-nums"
                        />
                        <button
                          type="submit"
                          disabled={busy}
                          className="px-3.5 h-10 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[12px] font-medium hover:bg-[#363636] disabled:opacity-50"
                        >
                          Verify
                        </button>
                      </div>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={handleResendEmailCode}
                        className="text-[12px] font-medium text-[#6D8196] hover:underline"
                      >
                        Resend email code
                      </button>
                    </form>
                  )}
                </div>

                {/* Phone OTP Block */}
                <div className="rounded-[10px] border border-[#CBCBCB] p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[#4A4A4A]">
                      <Phone className="w-4 h-4 text-[#6D8196] shrink-0" />
                      <span className="tabular-nums">{phone || 'Phone'}</span>
                    </span>
                    {phoneVerified ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-[#15803D] border border-emerald-200 shrink-0">
                        <CheckCircle2 className="w-3 h-3" /> Verified
                      </span>
                    ) : (
                      <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-orange-50 text-orange-800 border border-orange-200 shrink-0">
                        Pending
                      </span>
                    )}
                  </div>

                  {!phoneVerified && (
                    !phoneSent ? (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={handleSendPhoneCode}
                        className="w-full h-9 rounded-[8px] border border-[#CBCBCB] bg-white text-[#4A4A4A] text-[13px] font-medium hover:border-[#6D8196] disabled:opacity-50"
                      >
                        Send SMS Code
                      </button>
                    ) : (
                      <form onSubmit={handleVerifyPhoneCode} className="space-y-2">
                        {phoneDemoOtp && (
                          <div className="rounded-[6px] bg-orange-50 border border-orange-200 text-orange-900 px-2.5 py-1.5 text-[12px] flex items-center justify-between">
                            <span>Demo SMS OTP (Twilio not set):</span>
                            <strong className="tracking-widest tabular-nums">{phoneDemoOtp}</strong>
                          </div>
                        )}
                        <div className="flex gap-2">
                          <input
                            required
                            placeholder="6-digit SMS OTP"
                            value={phoneOtpInput}
                            onChange={(e) => setPhoneOtpInput(e.target.value)}
                            className="flex-1 h-10 px-3 rounded-[8px] border border-[#CBCBCB] text-[13px] tabular-nums"
                          />
                          <button
                            type="submit"
                            disabled={busy}
                            className="px-3.5 h-10 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[12px] font-medium hover:bg-[#363636] disabled:opacity-50"
                          >
                            Verify
                          </button>
                        </div>
                      </form>
                    )
                  )}
                </div>

                <button
                  type="button"
                  onClick={finishVerification}
                  className={`w-full h-11 rounded-[8px] text-[14px] font-medium transition ${
                    emailVerified && phoneVerified
                      ? 'bg-[#15803D] text-white hover:bg-emerald-800'
                      : 'bg-[#4A4A4A] text-[#FFFFE3] hover:bg-[#363636]'
                  }`}
                >
                  {emailVerified && phoneVerified ? 'Continue to Citizen Portal' : 'Continue to Portal (verify later)'}
                </button>
              </div>
            )}

            {tab === 'forgot' && !demoOtp && (
              <form onSubmit={handleForgot} className="space-y-3.5">
                <div className="text-[14px] font-medium text-[#0B1F3A]">Reset Password</div>
                <input required type="email" placeholder="Registered email" value={email} onChange={(e) => setEmail(e.target.value)} className="w-full h-11 px-3.5 rounded-[8px] border border-[#E2E8F0] text-[14px]" />
                <button type="submit" disabled={busy} className="w-full h-11 rounded-[8px] bg-[#1D4ED8] text-white text-[14px] font-medium">
                  Generate Reset OTP
                </button>
                <button type="button" onClick={() => { setTab('login'); setError(''); }} className="w-full h-9 text-[13px] text-slate-600 hover:text-[#0B1F3A]">
                  ← Back to Sign In
                </button>
              </form>
            )}

            {tab === 'forgot' && demoOtp && (
              <form onSubmit={handleReset} className="space-y-3.5">
                <input required placeholder="OTP Code" value={otpInput} onChange={(e) => setOtpInput(e.target.value)} className="w-full h-11 px-3.5 rounded-[8px] border border-[#E2E8F0] text-[14px] tabular-nums" />
                <div className="relative">
                  <input
                    required
                    type={showPassword ? 'text' : 'password'}
                    placeholder="New Strong Password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="w-full h-11 pl-3.5 pr-11 rounded-[8px] border border-[#E2E8F0] text-[14px]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    title={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-slate-500 hover:text-[#0B1F3A] transition"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                <button type="submit" disabled={busy} className="w-full h-11 rounded-[8px] bg-[#15803D] text-white text-[14px] font-medium">
                  Update Password
                </button>
                <button type="button" onClick={() => { setTab('login'); setDemoOtp(null); setError(''); }} className="w-full h-9 text-[13px] text-slate-600 hover:text-[#0B1F3A]">
                  ← Back to Sign In
                </button>
              </form>
            )}
          </div>

          {/* Centered Change Portal button at bottom */}
          <div className="flex justify-center pt-1">
            <button
              type="button"
              onClick={() => choosePortal(null)}
              className="group inline-flex items-center gap-2 px-5 h-10 rounded-full border border-[#CBCBCB] bg-white text-[13px] font-medium text-[#4A4A4A] hover:border-[#6D8196] hover:text-[#6D8196] hover:shadow-sm transition-all duration-200"
            >
              <ArrowLeft className="w-4 h-4 transition-transform duration-200 group-hover:-translate-x-0.5" />
              Change Portal
            </button>
          </div>
        </div>
      </div>
        )}
      </main>
      <div id="voxora-recaptcha-auth" />
    </div>
  );
};
