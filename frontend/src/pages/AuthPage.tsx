import { Brand, Rosette, Palace } from "@/components/art";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  LogOut,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { Badge, Button, Card } from "@/components/Primitives";
import { Skeleton } from "@/components/Skeletons";
import {
  completeGoogleOnboardingPassword,
  confirmPasswordResetWithCode,
  isFirebaseConfigured,
  requestPasswordReset,
  signInWithEmailPassword,
  signInWithGoogle,
  signOutOrganizer,
  validatePasswordStrength,
  verifyPasswordResetActionCode,
  type AuthSession,
} from "@/services/auth";

export type AuthViewMode =
  | "login"
  | "register"
  | "create-password"
  | "forgot"
  | "reset"
  | "reset-success"
  | "profile";

interface AuthPageProps {
  session: AuthSession | null;
  resetOobCode?: string | null;
  onAuthenticated: (session: AuthSession) => void;
  onSignedOut: () => void;
  onGoDashboard?: () => void;
  onClearResetParams?: () => void;
}

function GoogleMark() {
  return (
    <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.1z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
      />
      <path
        fill="#EA4335"
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
      />
    </svg>
  );
}

export function AuthPage({
  session,
  resetOobCode,
  onAuthenticated,
  onSignedOut,
  onGoDashboard,
  onClearResetParams,
}: AuthPageProps) {
  const isSignedInProfile = Boolean(session && session.onboardingCompleted && !session.needsPasswordSetup);
  const initialMode: AuthViewMode = resetOobCode
    ? "reset"
    : session?.needsPasswordSetup
      ? "create-password"
      : isSignedInProfile
        ? "profile"
        : "login";

  const [mode, setMode] = useState<AuthViewMode>(initialMode);
  const [email, setEmail] = useState(session?.email || "");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberSession, setRememberSession] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Reset link verification state
  const [verifyingCode, setVerifyingCode] = useState(false);
  const [resetTargetEmail, setResetTargetEmail] = useState<string | null>(null);
  const [resetCodeError, setResetCodeError] = useState<string | null>(null);

  const firebaseReady = isFirebaseConfigured();
  const strength = validatePasswordStrength(password);
  const passwordsMatch = password.length > 0 && password === confirmPassword;

  useEffect(() => {
    if (resetOobCode) {
      setMode("reset");
      setVerifyingCode(true);
      setResetCodeError(null);
      verifyPasswordResetActionCode(resetOobCode)
        .then((verifiedEmail) => {
          setResetTargetEmail(verifiedEmail);
        })
        .catch((err) => {
          setResetCodeError(err instanceof Error ? err.message : "Invalid or expired password reset link.");
        })
        .finally(() => setVerifyingCode(false));
    }
  }, [resetOobCode]);

  useEffect(() => {
    if (session?.needsPasswordSetup && !resetOobCode) {
      setMode("create-password");
      setEmail(session.email);
    } else if (isSignedInProfile && !resetOobCode && mode !== "forgot" && mode !== "reset" && mode !== "reset-success") {
      setMode("profile");
      setEmail(session?.email || "");
    } else if (!session && mode === "profile") {
      setMode("login");
    }
  }, [session?.needsPasswordSetup, session?.email, isSignedInProfile, resetOobCode]);

  const handleGoogleContinue = async () => {
    if (busy) return;
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      const nextSession = await signInWithGoogle(rememberSession);
      if (nextSession.needsPasswordSetup) {
        setPassword("");
        setConfirmPassword("");
        setMode("create-password");
        setInfo("Google verified. Create a password once so you can also sign in with email & password.");
      } else {
        onAuthenticated(nextSession);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Sign-In failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleEmailLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      const nextSession = await signInWithEmailPassword(email, password, rememberSession);
      onAuthenticated(nextSession);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleCompleteOnboarding = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setInfo(null);
    if (!strength.isValid) {
      setError("Please satisfy every password strength rule before continuing.");
      return;
    }
    if (!passwordsMatch) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const { session: completed } = await completeGoogleOnboardingPassword(password);
      setPassword("");
      setConfirmPassword("");
      onAuthenticated(completed);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to finish password setup.");
    } finally {
      setBusy(false);
    }
  };

  const handleForgotSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      const idemKey = typeof crypto !== "undefined" && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}`;
      const msg = await requestPasswordReset(email, idemKey);
      setInfo(msg);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to submit recovery request.");
    } finally {
      setBusy(false);
    }
  };

  const handleResetPasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy || !resetOobCode) return;
    setError(null);
    if (!strength.isValid) {
      setError("Please satisfy every password strength rule before saving.");
      return;
    }
    if (!passwordsMatch) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await confirmPasswordResetWithCode(resetOobCode, password);
      setPassword("");
      setConfirmPassword("");
      onClearResetParams?.();
      setMode("reset-success");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset password.");
    } finally {
      setBusy(false);
    }
  };

  const renderStrengthChecklist = () => {
    const rules = [
      { ok: strength.minLength, label: "At least 8 characters" },
      { ok: strength.hasUpper, label: "One uppercase letter" },
      { ok: strength.hasLower, label: "One lowercase letter" },
      { ok: strength.hasNumber, label: "One number" },
      { ok: strength.hasSymbol, label: "One symbol (!@#$%...)" },
      { ok: passwordsMatch, label: "Passwords match" },
    ];
    return (
      <ul className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-xs pt-1" aria-label="Password strength requirements">
        {rules.map((r) => (
          <li
            key={r.label}
            className={`flex items-center gap-1.5 ${
              r.ok ? "text-[var(--color-success-text)]" : "text-[var(--color-text-muted)]"
            }`}
          >
            <Check className={`w-3.5 h-3.5 shrink-0 ${r.ok ? "opacity-100" : "opacity-35"}`} />
            <span>{r.label}</span>
          </li>
        ))}
      </ul>
    );
  };

  return (
    <div className={mode === "profile" ? "mx-auto max-w-lg" : "grid min-h-dvh lg:grid-cols-2"}>
      {mode !== "profile" && (<div data-theme="ceremonial" className="relative isolate flex min-h-[270px] flex-col items-center justify-center overflow-hidden bg-primary p-6 text-center text-paper lg:min-h-dvh lg:justify-start lg:pt-16"><div className="pointer-events-none absolute inset-3 rounded-xl border border-gold-light/50"/><Rosette className="pointer-events-none absolute -top-16 -left-16 size-72 text-gold/25"/><Brand/><Palace className="pointer-events-none absolute bottom-0 left-1/2 hidden w-[95%] max-w-[720px] -translate-x-1/2 lg:block"/><h1 className="relative mt-6 max-w-lg font-display text-5xl leading-none font-bold lg:mt-12 lg:text-6xl">Every guest deserves a perfect place.</h1><p className="relative mt-3 lg:text-lg">Celebrate togetherness while we simplify the details.</p></div>)}
      <div className="grid place-items-center px-4 py-6 sm:p-10">
      <Card className="w-full max-w-md p-5 sm:p-8 space-y-6">
        <div className="space-y-2">
          <Badge tone={firebaseReady ? "success" : "sage"} icon={<ShieldCheck className="w-3.5 h-3.5" />}>
            {firebaseReady ? "Organizer Workspace" : "Local Development Auth Mode"}
          </Badge>
          <h1 className="font-display text-4xl leading-none font-bold">
            {mode === "profile"
              ? "Organizer Profile"
              : mode === "login"
                ? "Welcome to Shaadi"
                : mode === "register"
                  ? "Google-Verified Registration"
                  : mode === "create-password"
                    ? "Create Your Password"
                    : mode === "forgot"
                      ? "Recover Password"
                      : mode === "reset"
                        ? "Choose New Password"
                        : "Password Reset Complete"}
          </h1>
          <p className="text-sm text-[var(--color-text-secondary)]">
            {mode === "profile"
              ? "Your organizer account is active and secured for managing wedding events and seating plans."
              : mode === "login"
                ? "Sign in with Google or your linked email and password to manage your wedding seating plans."
                : mode === "register"
                  ? "New organizer accounts register exclusively via Google Sign-In, then link a password onto the same account."
                  : mode === "create-password"
                    ? "Finish onboarding by linking a password to your verified Google profile."
                    : mode === "forgot"
                      ? "Enter your registered email address and we will email a secure recovery link through Amazon SES."
                      : mode === "reset"
                        ? "Set a strong new password for your organizer account."
                        : "Your password has been updated. You can now sign in with Google or your new password."}
          </p>
        </div>

        {mode === "profile" && session ? (
          <div className="space-y-5">
            <div className="p-4 rounded-[var(--radius-md)] bg-[var(--color-surface-muted)] border border-[var(--color-border)] flex items-center gap-3.5 min-w-0">
              {session.photoUrl ? (
                <img src={session.photoUrl} alt="" className="w-11 h-11 rounded-full object-cover shrink-0" />
              ) : (
                <div className="w-11 h-11 rounded-full bg-[var(--color-sage-soft)] text-[var(--color-sage-strong)] flex items-center justify-center font-semibold text-base shrink-0">
                  {(session.displayName || session.email || "O").slice(0, 1).toUpperCase()}
                </div>
              )}
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-[var(--color-text-primary)] truncate">
                  {session.displayName || "Wedding Organizer"}
                </p>
                <p className="text-xs text-[var(--color-text-secondary)] truncate">{session.email}</p>
              </div>
              <Badge tone="success" className="shrink-0">
                Active
              </Badge>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)]">
                <p className="text-[var(--color-text-muted)]">Onboarding</p>
                <p className="font-medium text-[var(--color-text-primary)] mt-0.5">Verified &amp; Complete</p>
              </div>
              <div className="p-3 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)]">
                <p className="text-[var(--color-text-muted)]">Sign-In Methods</p>
                <p className="font-medium text-[var(--color-text-primary)] mt-0.5">
                  {session.providers?.length ? session.providers.join(", ") : "Google & Email/Password"}
                </p>
              </div>
              <div className="p-3 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] sm:col-span-2">
                <p className="text-[var(--color-text-muted)]">Organizer UID</p>
                <p className="font-mono text-[11px] text-[var(--color-text-primary)] mt-0.5 break-all">
                  {session.uid}
                </p>
              </div>
            </div>

            <div className="space-y-2.5 pt-1">
              {onGoDashboard ? (
                <Button type="button" size="lg" className="w-full" onClick={onGoDashboard}>
                  Back to Dashboard
                </Button>
              ) : null}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <Button
                  type="button"
                  variant="secondary"
                  size="md"
                  className="w-full"
                  onClick={() => {
                    setEmail(session.email);
                    setError(null);
                    setInfo(null);
                    setMode("forgot");
                  }}
                >
                  Reset Password
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="md"
                  className="w-full"
                  icon={<LogOut className="w-3.5 h-3.5" />}
                  onClick={async () => {
                    await signOutOrganizer();
                    onSignedOut();
                    setMode("login");
                  }}
                >
                  Sign Out
                </Button>
              </div>
            </div>
          </div>
        ) : null}

        {(mode === "login" || mode === "register") && (
          <div className="grid grid-cols-2 gap-1 p-1 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`py-1.5 text-sm font-medium rounded-[4px] transition-colors cursor-pointer ${
                mode === "login"
                  ? "bg-[var(--color-surface)] text-[var(--color-text-primary)] shadow-[var(--shadow-subtle)]"
                  : "text-[var(--color-text-secondary)]"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`py-1.5 text-sm font-medium rounded-[4px] transition-colors cursor-pointer ${
                mode === "register"
                  ? "bg-[var(--color-surface)] text-[var(--color-text-primary)] shadow-[var(--shadow-subtle)]"
                  : "text-[var(--color-text-secondary)]"
              }`}
            >
              Register (Google)
            </button>
          </div>
        )}

        {error ? (
          <div
            role="alert"
            className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-danger-bg)] border border-[var(--color-danger-border)] text-xs text-[var(--color-danger-text)] flex items-start gap-2"
          >
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        ) : null}

        {info ? (
          <div
            role="status"
            className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-info-bg)] border border-[var(--color-info-border)] text-xs text-[var(--color-info-text)]"
          >
            {info}
          </div>
        ) : null}

        {/* SCREEN 1: LOGIN */}
        {mode === "login" && (
          <div className="space-y-5">
            <Button
              type="button"
              variant="secondary"
              size="lg"
              className="w-full"
              loading={busy}
              loadingText="Verifying Google account..."
              onClick={handleGoogleContinue}
              icon={<GoogleMark />}
            >
              Continue with Google
            </Button>

            <div className="relative flex items-center py-1">
              <div className="flex-grow border-t border-[var(--color-border)]" />
              <span className="px-3 text-[11px] uppercase tracking-wider text-[var(--color-text-muted)]">
                or email & password
              </span>
              <div className="flex-grow border-t border-[var(--color-border)]" />
            </div>

            <form className="space-y-4" onSubmit={handleEmailLogin}>
              <div className="space-y-1.5">
                <label htmlFor="auth-email" className="text-xs font-medium text-[var(--color-text-secondary)]">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
                  <input
                    id="auth-email"
                    type="email"
                    required={firebaseReady}
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full h-10 pl-9 pr-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label htmlFor="auth-password" className="text-xs font-medium text-[var(--color-text-secondary)]">
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setMode("forgot");
                      setError(null);
                      setInfo(null);
                    }}
                    className="text-xs font-medium text-[var(--color-sage-strong)] hover:underline cursor-pointer"
                  >
                    Forgot password?
                  </button>
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
                  <input
                    id="auth-password"
                    type={showPassword ? "text" : "password"}
                    required={firebaseReady}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={firebaseReady ? "Enter your password" : "Optional in local dev mode"}
                    className="w-full h-10 pl-9 pr-10 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
                  />
                  <button
                    type="button"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-2.5 top-2.5 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] cursor-pointer"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <label className="flex items-center gap-2 text-xs text-[var(--color-text-secondary)] cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={rememberSession}
                  onChange={(e) => setRememberSession(e.target.checked)}
                  className="rounded border-[var(--color-border-strong)] accent-[var(--color-sage)]"
                />
                <span>Remember this session on this device</span>
              </label>

              <Button type="submit" size="lg" className="w-full" loading={busy} loadingText="Signing in...">
                Sign In &amp; Open Dashboard
              </Button>
            </form>
          </div>
        )}

        {/* SCREEN 2: GOOGLE-ONLY REGISTRATION */}
        {mode === "register" && (
          <div className="space-y-4">
            <div className="p-3.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)] border border-[var(--color-border)] text-xs text-[var(--color-text-secondary)] space-y-1.5 leading-relaxed">
              <p className="font-semibold text-[var(--color-text-primary)]">How registration works:</p>
              <p>1. Verify your Google account using Continue with Google.</p>
              <p>2. Create a strong password linked to that same organizer UID.</p>
              <p>3. Receive your welcome confirmation email and enter your dashboard.</p>
            </div>
            <Button
              type="button"
              size="lg"
              className="w-full"
              loading={busy}
              loadingText="Connecting Google..."
              onClick={handleGoogleContinue}
              icon={<GoogleMark />}
            >
              Continue with Google to Register
            </Button>
          </div>
        )}

        {/* SCREEN 3: FIRST-TIME PASSWORD CREATION (ONBOARDING) */}
        {mode === "create-password" && (
          <form className="space-y-4" onSubmit={handleCompleteOnboarding}>
            {session ? (
              <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)] border border-[var(--color-border)] flex items-center gap-3">
                {session.photoUrl ? (
                  <img src={session.photoUrl} alt="" className="w-9 h-9 rounded-full object-cover shrink-0" />
                ) : (
                  <div className="w-9 h-9 rounded-full bg-[var(--color-sage-soft)] text-[var(--color-sage-strong)] flex items-center justify-center font-semibold text-sm">
                    {session.displayName.slice(0, 1).toUpperCase()}
                  </div>
                )}
                <div className="min-w-0">
                  <p className="text-sm font-medium truncate">{session.displayName}</p>
                  <p className="text-xs text-[var(--color-text-secondary)] truncate">{session.email}</p>
                </div>
              </div>
            ) : null}

            <div className="space-y-1.5">
              <label htmlFor="onboard-password" className="text-xs font-medium text-[var(--color-text-secondary)]">
                New Password
              </label>
              <div className="relative">
                <KeyRound className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
                <input
                  id="onboard-password"
                  type={showPassword ? "text" : "password"}
                  required
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full h-10 pl-9 pr-10 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-2.5 top-2.5 text-[var(--color-text-muted)] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="onboard-confirm" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Confirm Password
              </label>
              <input
                id="onboard-confirm"
                type={showPassword ? "text" : "password"}
                required
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full h-10 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
              />
            </div>

            {renderStrengthChecklist()}

            <Button type="submit" size="lg" className="w-full" loading={busy} loadingText="Linking password & finishing setup...">
              Link Password &amp; Open Dashboard
            </Button>
          </form>
        )}

        {/* SCREEN 4: FORGOT PASSWORD */}
        {mode === "forgot" && (
          <form className="space-y-4" onSubmit={handleForgotSubmit}>
            <div className="space-y-1.5">
              <label htmlFor="forgot-email" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Registered Email Address
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
                <input
                  id="forgot-email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full h-10 pl-9 pr-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
                />
              </div>
            </div>

            <Button type="submit" size="lg" className="w-full" loading={busy} loadingText="Sending recovery email...">
              Send Password Reset Link
            </Button>

            <button
              type="button"
              onClick={() => {
                setMode(isSignedInProfile ? "profile" : "login");
                setError(null);
              }}
              className="w-full flex items-center justify-center gap-1.5 text-xs font-medium text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] cursor-pointer pt-1"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>{isSignedInProfile ? "Back to Profile" : "Back to Sign In"}</span>
            </button>
          </form>
        )}

        {/* SCREEN 5: RESET PASSWORD */}
        {mode === "reset" && (
          <div className="space-y-4">
            {verifyingCode ? (
              <div className="space-y-3" aria-busy="true" aria-label="Verifying recovery link">
                <Skeleton className="h-5 w-2/3" />
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : resetCodeError ? (
              <div className="space-y-4">
                <div
                  role="alert"
                  className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-danger-bg)] border border-[var(--color-danger-border)] text-xs text-[var(--color-danger-text)]"
                >
                  {resetCodeError}
                </div>
                <Button
                  type="button"
                  size="lg"
                  className="w-full"
                  onClick={() => {
                    onClearResetParams?.();
                    setMode("forgot");
                  }}
                >
                  Request a New Reset Link
                </Button>
              </div>
            ) : (
              <form className="space-y-4" onSubmit={handleResetPasswordSubmit}>
                {resetTargetEmail ? (
                  <p className="text-xs text-[var(--color-text-secondary)]">
                    Resetting password for <strong>{resetTargetEmail}</strong>
                  </p>
                ) : null}
                <div className="space-y-1.5">
                  <label htmlFor="reset-password" className="text-xs font-medium text-[var(--color-text-secondary)]">
                    New Password
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
                    <input
                      id="reset-password"
                      type={showPassword ? "text" : "password"}
                      required
                      autoComplete="new-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full h-10 pl-9 pr-10 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-2.5 top-2.5 text-[var(--color-text-muted)] cursor-pointer"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="reset-confirm" className="text-xs font-medium text-[var(--color-text-secondary)]">
                    Confirm New Password
                  </label>
                  <input
                    id="reset-confirm"
                    type={showPassword ? "text" : "password"}
                    required
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full h-10 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
                  />
                </div>
                {renderStrengthChecklist()}
                <Button type="submit" size="lg" className="w-full" loading={busy} loadingText="Updating password...">
                  Update Password
                </Button>
              </form>
            )}
          </div>
        )}

        {/* SCREEN 6: PASSWORD RESET SUCCESSFUL */}
        {mode === "reset-success" && (
          <div className="space-y-4">
            <div className="p-4 rounded-[var(--radius-sm)] bg-[var(--color-success-bg)] border border-[var(--color-success-border)] flex items-start gap-3 text-xs text-[var(--color-success-text)]">
              <CheckCircle2 className="w-5 h-5 shrink-0" />
              <div>
                <p className="font-semibold">Password updated successfully</p>
                <p className="mt-1">Both Google Sign-In and your new password remain linked to your account.</p>
              </div>
            </div>
            <Button
              type="button"
              size="lg"
              className="w-full"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
            >
              Return to Sign In
            </Button>
          </div>
        )}
      </Card>
      </div>
    </div>
  );
}
