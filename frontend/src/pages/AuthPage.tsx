import { useState } from "react";
import { Lock, Mail, ShieldCheck } from "lucide-react";
import { Badge, Button, Card } from "@/components/Primitives";

export function AuthPage({ onContinue }: { onContinue: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");

  return (
    <div className="max-w-md mx-auto py-8">
      <Card className="p-6 sm:p-8 space-y-6">
        <div className="space-y-2">
          <Badge tone="sage" icon={<ShieldCheck className="w-3.5 h-3.5" />}>
            Amazon Cognito Authentication
          </Badge>
          <h1 className="font-editorial text-2xl font-semibold">
            {mode === "login" ? "Organizer Sign In" : "Create Organizer Account"}
          </h1>
          <p className="text-sm text-[var(--color-text-secondary)]">
            Sign in to manage wedding events, guest constraints, and versioned seating plans.
          </p>
        </div>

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

        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            onContinue();
          }}
        >
          {mode === "register" ? (
            <div className="space-y-1.5">
              <label htmlFor="auth-name" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Organizer Name
              </label>
              <input
                id="auth-name"
                type="text"
                defaultValue="Anant Saxena"
                className="w-full h-10 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
              />
            </div>
          ) : null}

          <div className="space-y-1.5">
            <label htmlFor="auth-email" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Email Address
            </label>
            <div className="relative">
              <Mail className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
              <input
                id="auth-email"
                type="email"
                defaultValue="organizer@ivbits.example"
                className="w-full h-10 pl-9 pr-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="auth-password" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Password
            </label>
            <div className="relative">
              <Lock className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-3" />
              <input
                id="auth-password"
                type="password"
                defaultValue="••••••••••••"
                className="w-full h-10 pl-9 pr-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
              />
            </div>
          </div>

          <Button type="submit" size="lg" className="w-full">
            {mode === "login" ? "Continue to Dashboard" : "Create Account (Preview)"}
          </Button>
        </form>

        <p className="text-xs text-[var(--color-text-muted)] text-center">
          Cognito JWT integration connects in Phase 6 &amp; Phase 7.
        </p>
      </Card>
    </div>
  );
}
