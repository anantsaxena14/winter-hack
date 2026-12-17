import { useState } from "react";
import { Lock, LogOut, Mail, ShieldCheck } from "lucide-react";
import { Badge, Button, Card } from "@/components/Primitives";
import {
  clearSession,
  confirmSignUpOrganizer,
  isCognitoConfigured,
  signInOrganizer,
  signUpOrganizer,
  type AuthSession,
} from "@/services/auth";

interface AuthPageProps {
  session: AuthSession | null;
  onAuthenticated: (session: AuthSession) => void;
  onSignedOut: () => void;
}

export function AuthPage({ session, onAuthenticated, onSignedOut }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register" | "confirm">("login");
  const [email, setEmail] = useState(session?.email || "organizer@local.dev");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const cognitoReady = isCognitoConfigured();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      if (mode === "login") {
        const nextSession = await signInOrganizer(email, password);
        onAuthenticated(nextSession);
      } else if (mode === "register") {
        await signUpOrganizer(email, password);
        if (cognitoReady) {
          setInfo("Verification code sent to your email. Enter it below to confirm.");
          setMode("confirm");
        } else {
          const nextSession = await signInOrganizer(email, password);
          onAuthenticated(nextSession);
        }
      } else {
        await confirmSignUpOrganizer(email, code);
        setInfo("Email verified. You can now sign in.");
        setMode("login");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-md mx-auto py-8">
      <Card className="p-6 sm:p-8 space-y-6">
        <div className="space-y-2">
          <Badge tone={cognitoReady ? "success" : "sage"} icon={<ShieldCheck className="w-3.5 h-3.5" />}>
            {cognitoReady ? "Amazon Cognito User Pool" : "Local Development Auth Mode"}
          </Badge>
          <h1 className="font-editorial text-2xl font-semibold">
            {mode === "login"
              ? "Organizer Sign In"
              : mode === "register"
                ? "Create Organizer Account"
                : "Verify Email Code"}
          </h1>
          <p className="text-sm text-[var(--color-text-secondary)]">
            {cognitoReady
              ? "Authenticate with your Cognito organizer account to manage events."
              : "Connected to local development API (127.0.0.1:3001). Configure VITE_COGNITO_CLIENT_ID for Cognito JWT login."}
          </p>
        </div>

        {session ? (
          <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-success-bg)] border border-[var(--color-success-border)] flex items-center justify-between gap-2 text-xs text-[var(--color-success-text)]">
            <span>Signed in as {session.email}</span>
            <Button
              variant="secondary"
              size="sm"
              icon={<LogOut className="w-3.5 h-3.5" />}
              onClick={() => {
                clearSession();
                onSignedOut();
              }}
            >
              Sign Out
            </Button>
          </div>
        ) : null}

        <div className="grid grid-cols-2 gap-1 p-1 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
          <button
            type="button"
            onClick={() => setMode("login")}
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
            onClick={() => setMode("register")}
            className={`py-1.5 text-sm font-medium rounded-[4px] transition-colors cursor-pointer ${
              mode === "register"
                ? "bg-[var(--color-surface)] text-[var(--color-text-primary)] shadow-[var(--shadow-subtle)]"
                : "text-[var(--color-text-secondary)]"
            }`}
          >
            Register
          </button>
        </div>

        {error ? (
          <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-danger-bg)] border border-[var(--color-danger-border)] text-xs text-[var(--color-danger-text)]">
            {error}
          </div>
        ) : null}
        {info ? (
          <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-info-bg)] border border-[var(--color-info-border)] text-xs text-[var(--color-info-text)]">
            {info}
          </div>
        ) : null}

        <form className="space-y-4" onSubmit={handleSubmit}>
          <div className="space-y-1.5">
            <label htmlFor="auth-email" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Email Address
            </label>
            <div className="relative">
              <Mail className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
              <input
                id="auth-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full h-10 pl-9 pr-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
              />
            </div>
          </div>

          {mode === "confirm" ? (
            <div className="space-y-1.5">
              <label htmlFor="auth-code" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Confirmation Code
              </label>
              <input
                id="auth-code"
                type="text"
                required
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className="w-full h-10 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
              />
            </div>
          ) : (
            <div className="space-y-1.5">
              <label htmlFor="auth-password" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
                <input
                  id="auth-password"
                  type="password"
                  required={cognitoReady}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={cognitoReady ? "Enter Cognito password" : "Optional in local dev mode"}
                  className="w-full h-10 pl-9 pr-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
                />
              </div>
            </div>
          )}

          <Button type="submit" size="lg" className="w-full" disabled={busy}>
            {busy
              ? "Please wait..."
              : mode === "login"
                ? "Sign In & Open Dashboard"
                : mode === "register"
                  ? "Create Organizer Account"
                  : "Confirm Email"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
