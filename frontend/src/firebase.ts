/// <reference types="vite/client" />
import { initializeApp, getApps, type FirebaseApp } from 'firebase/app';
import {
  getAuth,
  RecaptchaVerifier,
  signInWithPhoneNumber,
  signOut,
  type Auth,
  type ConfirmationResult,
} from 'firebase/auth';

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || '',
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || '',
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || '',
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || '',
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || '',
  appId: import.meta.env.VITE_FIREBASE_APP_ID || '',
};

export const isFirebasePhoneConfigured = Boolean(
  firebaseConfig.apiKey &&
    firebaseConfig.authDomain &&
    firebaseConfig.projectId &&
    firebaseConfig.appId
);

let cachedApp: FirebaseApp | null = null;
let cachedAuth: Auth | null = null;
let activeVerifier: RecaptchaVerifier | null = null;

function getFirebaseAuth(): Auth {
  if (!isFirebasePhoneConfigured) {
    throw new Error('Firebase Phone Auth is not configured in frontend/.env.');
  }
  if (!cachedApp) {
    cachedApp = getApps().length ? getApps()[0] : initializeApp(firebaseConfig);
  }
  if (!cachedAuth) {
    cachedAuth = getAuth(cachedApp);
  }
  return cachedAuth;
}

export function clearRecaptcha(): void {
  if (activeVerifier) {
    try {
      activeVerifier.clear();
    } catch {
      // ignore cleanup errors
    }
    activeVerifier = null;
  }
}

export async function sendFirebasePhoneOtp(
  phone10Digits: string,
  containerId: string
): Promise<ConfirmationResult> {
  const digits = phone10Digits.replace(/\D/g, '');
  if (digits.length < 10) {
    throw new Error('Please enter a valid 10-digit phone number.');
  }
  const phoneE164 = digits.length === 10 ? `+91${digits}` : `+${digits}`;
  const auth = getFirebaseAuth();

  // Always reset any stale verifier before rendering a new one
  clearRecaptcha();
  activeVerifier = new RecaptchaVerifier(auth, containerId, {
    size: 'invisible',
  });

  try {
    return await signInWithPhoneNumber(auth, phoneE164, activeVerifier);
  } catch (err: any) {
    clearRecaptcha();
    throw new Error(formatFirebasePhoneError(err));
  }
}

export async function confirmFirebasePhoneOtp(
  confirmation: ConfirmationResult,
  otpCode: string
): Promise<string> {
  try {
    const cred = await confirmation.confirm(otpCode.trim());
    const idToken = await cred.user.getIdToken(true);
    // Keep VOXORA JWT as primary session; sign out transient Firebase auth session
    await signOut(getFirebaseAuth()).catch(() => undefined);
    clearRecaptcha();
    return idToken;
  } catch (err: any) {
    throw new Error(formatFirebasePhoneError(err));
  }
}

function formatFirebasePhoneError(err: any): string {
  const code = err?.code || '';
  if (code === 'auth/invalid-phone-number') return 'Please enter a valid phone number.';
  if (code === 'auth/invalid-verification-code') return 'Invalid SMS verification code.';
  if (code === 'auth/code-expired') return 'SMS code has expired. Please resend.';
  if (code === 'auth/too-many-requests') return 'Too many SMS attempts. Please wait and try again.';
  if (code === 'auth/billing-not-enabled') {
    return 'Real SMS requires Firebase Blaze plan (or add a test phone number in Firebase Console).';
  }
  if (code === 'auth/unauthorized-domain') {
    return 'Add localhost to Firebase Console → Authentication → Settings → Authorized domains.';
  }
  if (code === 'auth/captcha-check-failed') {
    return 'reCAPTCHA check failed. Refresh the page and try again.';
  }
  return err?.message || 'Phone verification failed.';
}

export type { ConfirmationResult };
