import { getApp, getApps, initializeApp, type FirebaseApp } from "firebase/app";
import {
  browserLocalPersistence,
  browserSessionPersistence,
  confirmPasswordReset,
  EmailAuthProvider,
  getAuth,
  getRedirectResult,
  GoogleAuthProvider,
  linkWithCredential,
  onIdTokenChanged,
  setPersistence,
  signInWithEmailAndPassword,
  signInWithPopup,
  signInWithRedirect,
  signOut,
  verifyPasswordResetCode,
  type Auth,
} from "firebase/auth";
import type { AuthMeDto, OnboardingCompleteResponse } from "@/types/api";

export interface AuthSession {
  uid: string;
  token: string;
  email: string;
  displayName: string;
  photoUrl?: string | null;
  mode: "firebase" | "local";
  onboardingCompleted: boolean;
  needsPasswordSetup: boolean;
  providers: string[];
}

export interface PasswordStrength {
  minLength: boolean;
  hasUpper: boolean;
  hasLower: boolean;
  hasNumber: boolean;
  hasSymbol: boolean;
  isValid: boolean;
}

const STORAGE_KEY = "shaadi_auth_session";
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:3001").replace(/\/$/, "");

const FIREBASE_CONFIG = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || "",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || "",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || "",
  appId: import.meta.env.VITE_FIREBASE_APP_ID || "",
};

export function isFirebaseConfigured(): boolean {
  return Boolean(FIREBASE_CONFIG.apiKey && FIREBASE_CONFIG.authDomain && FIREBASE_CONFIG.projectId);
}

let cachedAuth: Auth | null = null;

function getFirebaseAuth(): Auth {
  if (cachedAuth) return cachedAuth;
  const app: FirebaseApp = getApps().length > 0 ? getApp() : initializeApp(FIREBASE_CONFIG);
  cachedAuth = getAuth(app);
  return cachedAuth;
}

export function validatePasswordStrength(password: string): PasswordStrength {
  const minLength = password.length >= 8;
  const hasUpper = /[A-Z]/.test(password);
  const hasLower = /[a-z]/.test(password);
  const hasNumber = /\d/.test(password);
  const hasSymbol = /[^A-Za-z0-9]/.test(password);
  return {
    minLength,
    hasUpper,
    hasLower,
    hasNumber,
    hasSymbol,
    isValid: minLength && hasUpper && hasLower && hasNumber && hasSymbol,
  };
}

export function friendlyAuthError(err: unknown): string {
  const code = typeof err === "object" && err && "code" in err ? String((err as { code?: string }).code) : "";
  switch (code) {
    case "auth/invalid-credential":
    case "auth/wrong-password":
    case "auth/user-not-found":
      return "Incorrect email or password. Please verify your credentials or continue with Google.";
    case "auth/too-many-requests":
      return "Too many login attempts. Please wait a few minutes and try again.";
    case "auth/popup-closed-by-user":
      return "Google sign-in window was closed before completing verification.";
    case "auth/expired-action-code":
      return "This password reset link has expired. Please request a fresh reset email.";
    case "auth/invalid-action-code":
      return "This password reset link is invalid or has already been used.";
    case "auth/weak-password":
      return "Password does not meet security requirements.";
    case "auth/requires-recent-login":
      return "For your security, please click Continue with Google once more to finish setting your password.";
    case "auth/network-request-failed":
      return "Network error while contacting Firebase Authentication. Check your connection and retry.";
    default:
      return err instanceof Error ? err.message : "Authentication error. Please try again.";
  }
}

export function getSavedSession(): AuthSession | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY) || localStorage.getItem(STORAGE_KEY);
    if (raw) {
      return JSON.parse(raw) as AuthSession;
    }
  } catch {
    // ignore storage errors
  }
  if (!isFirebaseConfigured()) {
    return {
      uid: "local-organizer",
      token: "local:local-organizer",
      email: "organizer@local.dev",
      displayName: "Local Organizer",
      photoUrl: null,
      mode: "local",
      onboardingCompleted: true,
      needsPasswordSetup: false,
      providers: ["google.com", "password"],
    };
  }
  return null;
}

export function saveSession(session: AuthSession, remember = true): void {
  try {
    const payload = JSON.stringify(session);
    sessionStorage.setItem(STORAGE_KEY, payload);
    if (remember) {
      localStorage.setItem(STORAGE_KEY, payload);
    } else {
      localStorage.removeItem(STORAGE_KEY);
    }
  } catch {
    // ignore
  }
}

export function clearSession(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
}

export async function getFreshIdToken(): Promise<string | null> {
  if (!isFirebaseConfigured()) {
    return getSavedSession()?.token ?? "local:local-organizer";
  }
  const auth = getFirebaseAuth();
  if (auth.currentUser) {
    const fresh = await auth.currentUser.getIdToken();
    const prev = getSavedSession();
    if (prev && prev.token !== fresh) {
      saveSession({ ...prev, token: fresh }, true);
    }
    return fresh;
  }
  return getSavedSession()?.token ?? null;
}

async function fetchBackendAuthMe(idToken: string): Promise<AuthMeDto> {
  const res = await fetch(`${API_BASE_URL}/auth/me`, {
    method: "GET",
    headers: {
      Authorization: `Bearer ${idToken}`,
      "Content-Type": "application/json",
    },
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : {};
  if (!res.ok) {
    throw new Error(data?.error?.message || "Unable to verify organizer onboarding state.");
  }
  return data as AuthMeDto;
}

async function syncFirebaseSessionWithBackend(idToken: string, remember = true): Promise<AuthSession> {
  const me = await fetchBackendAuthMe(idToken);
  if (!me.eligible) {
    await signOut(getFirebaseAuth());
    clearSession();
    throw new Error(
      me.blocked_reason ||
        "Registration is restricted to verified Google Sign-In accounts. Please click Continue with Google."
    );
  }
  const session: AuthSession = {
    uid: me.firebase_uid,
    token: idToken,
    email: me.email,
    displayName: me.display_name,
    photoUrl: me.photo_url,
    mode: "firebase",
    onboardingCompleted: me.onboarding_completed,
    needsPasswordSetup: me.needs_password_setup,
    providers: me.auth_providers,
  };
  saveSession(session, remember);
  return session;
}

export function subscribeToAuthSession(onSessionChange: (session: AuthSession | null) => void): () => void {
  if (!isFirebaseConfigured()) {
    return () => {};
  }
  const auth = getFirebaseAuth();
  void getRedirectResult(auth)
    .then(async (cred) => {
      if (cred?.user) {
        const tok = await cred.user.getIdToken(true);
        const sess = await syncFirebaseSessionWithBackend(tok, true);
        onSessionChange(sess);
      }
    })
    .catch(() => {
      // handled on explicit login view
    });

  return onIdTokenChanged(auth, async (user) => {
    if (!user) {
      clearSession();
      onSessionChange(null);
      return;
    }
    try {
      const tok = await user.getIdToken();
      const prev = getSavedSession();
      if (prev && prev.uid === user.uid) {
        const next = { ...prev, token: tok };
        saveSession(next, true);
        onSessionChange(next);
      } else {
        const synced = await syncFirebaseSessionWithBackend(tok, true);
        onSessionChange(synced);
      }
    } catch {
      clearSession();
      onSessionChange(null);
    }
  });
}

export async function signInWithGoogle(remember = true): Promise<AuthSession> {
  if (!isFirebaseConfigured()) {
    const localSess: AuthSession = {
      uid: "local-organizer",
      token: "local:local-organizer",
      email: "organizer@local.dev",
      displayName: "Local Organizer",
      photoUrl: null,
      mode: "local",
      onboardingCompleted: true,
      needsPasswordSetup: false,
      providers: ["google.com", "password"],
    };
    saveSession(localSess, remember);
    return localSess;
  }

  const auth = getFirebaseAuth();
  await setPersistence(auth, remember ? browserLocalPersistence : browserSessionPersistence);
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });

  try {
    const cred = await signInWithPopup(auth, provider);
    const tok = await cred.user.getIdToken(true);
    return await syncFirebaseSessionWithBackend(tok, remember);
  } catch (err) {
    const code = typeof err === "object" && err && "code" in err ? String((err as { code?: string }).code) : "";
    if (code === "auth/popup-blocked") {
      await signInWithRedirect(auth, provider);
      throw new Error("Redirecting to Google Sign-In...");
    }
    throw new Error(friendlyAuthError(err));
  }
}

export async function signInWithEmailPassword(
  email: string,
  password: string,
  remember = true
): Promise<AuthSession> {
  if (!isFirebaseConfigured()) {
    const localSess: AuthSession = {
      uid: "local-organizer",
      token: "local:local-organizer",
      email: email || "organizer@local.dev",
      displayName: "Local Organizer",
      photoUrl: null,
      mode: "local",
      onboardingCompleted: true,
      needsPasswordSetup: false,
      providers: ["google.com", "password"],
    };
    saveSession(localSess, remember);
    return localSess;
  }

  const auth = getFirebaseAuth();
  await setPersistence(auth, remember ? browserLocalPersistence : browserSessionPersistence);
  try {
    const cred = await signInWithEmailAndPassword(auth, email.trim(), password);
    const tok = await cred.user.getIdToken(true);
    const session = await syncFirebaseSessionWithBackend(tok, remember);
    if (session.needsPasswordSetup || !session.onboardingCompleted) {
      await signOut(auth);
      clearSession();
      throw new Error("Please complete Google Sign-In onboarding before logging in with email and password.");
    }
    return session;
  } catch (err) {
    throw new Error(friendlyAuthError(err));
  }
}

export async function completeGoogleOnboardingPassword(password: string): Promise<{
  session: AuthSession;
  welcomeStatus: string;
}> {
  if (!isFirebaseConfigured()) {
    const localSess = getSavedSession()!;
    return { session: localSess, welcomeStatus: "DISABLED" };
  }

  const strength = validatePasswordStrength(password);
  if (!strength.isValid) {
    throw new Error("Password must be at least 8 characters with uppercase, lowercase, number, and symbol.");
  }

  const auth = getFirebaseAuth();
  const user = auth.currentUser;
  if (!user || !user.email) {
    throw new Error("No active Google authentication session found. Please click Continue with Google.");
  }

  const hasPasswordAlready = user.providerData.some((p) => p.providerId === "password");
  if (!hasPasswordAlready) {
    try {
      const cred = EmailAuthProvider.credential(user.email, password);
      await linkWithCredential(user, cred);
    } catch (err) {
      const code = typeof err === "object" && err && "code" in err ? String((err as { code?: string }).code) : "";
      if (code !== "auth/provider-already-linked") {
        throw new Error(friendlyAuthError(err));
      }
    }
  }

  const freshToken = await user.getIdToken(true);
  const res = await fetch(`${API_BASE_URL}/auth/onboarding/complete`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${freshToken}`,
      "Content-Type": "application/json",
    },
    body: "{}",
  });
  const text = await res.text();
  const data = (text ? JSON.parse(text) : {}) as OnboardingCompleteResponse & {
    error?: { message?: string };
    message?: string;
  };
  if (!res.ok) {
    throw new Error(data?.error?.message || data?.message || "Could not finalize organizer onboarding.");
  }
  const refreshedToken = await user.getIdToken(true);

  const session: AuthSession = {
    uid: data.profile.organizer_id,
    token: refreshedToken,
    email: data.profile.email,
    displayName: data.profile.display_name,
    photoUrl: data.profile.photo_url,
    mode: "firebase",
    onboardingCompleted: true,
    needsPasswordSetup: false,
    providers: data.profile.auth_providers,
  };
  saveSession(session, true);
  return { session, welcomeStatus: data.welcome_email?.status || "ACCEPTED_BY_SES" };
}

export async function requestPasswordReset(email: string, idempotencyKey: string): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/auth/forgot-password`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": idempotencyKey,
    },
    body: JSON.stringify({ email: email.trim().toLowerCase() }),
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : {};
  if (!res.ok) {
    throw new Error(data?.error?.message || "Unable to submit password reset request.");
  }
  return String(
    data.message || "If an eligible account exists for this email address, a password reset link will be sent."
  );
}

export async function verifyPasswordResetActionCode(oobCode: string): Promise<string> {
  if (!isFirebaseConfigured()) {
    throw new Error("Firebase client configuration is required to verify reset links.");
  }
  const auth = getFirebaseAuth();
  try {
    return await verifyPasswordResetCode(auth, oobCode);
  } catch (err) {
    throw new Error(friendlyAuthError(err));
  }
}

export async function confirmPasswordResetWithCode(oobCode: string, newPassword: string): Promise<void> {
  if (!isFirebaseConfigured()) {
    throw new Error("Firebase client configuration is required to reset passwords.");
  }
  const strength = validatePasswordStrength(newPassword);
  if (!strength.isValid) {
    throw new Error("Password must be at least 8 characters with uppercase, lowercase, number, and symbol.");
  }
  const auth = getFirebaseAuth();
  try {
    await confirmPasswordReset(auth, oobCode, newPassword);
  } catch (err) {
    throw new Error(friendlyAuthError(err));
  }
}

export async function signOutOrganizer(): Promise<void> {
  if (isFirebaseConfigured()) {
    try {
      await signOut(getFirebaseAuth());
    } catch {
      // ignore sign-out error
    }
  }
  clearSession();
}
