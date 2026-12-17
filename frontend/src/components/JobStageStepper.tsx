import { Check, Loader2 } from "lucide-react";
import type { SolverStage } from "@/types/ui";

const STAGES: { key: SolverStage; label: string; detail: string }[] = [
  { key: "QUEUED", label: "Queued", detail: "Snapshot locked at event version" },
  { key: "VALIDATING", label: "Validating", detail: "Schema and relationship graph check" },
  { key: "PRECHECK", label: "Pre-check", detail: "Capacity & accessibility feasibility" },
  { key: "SOLVING", label: "CP-SAT Solver", detail: "Optimizing seating & disruption" },
  { key: "VERIFYING", label: "Verifying", detail: "Independent hard-constraint audit" },
  { key: "SUCCEEDED", label: "Persisted", detail: "Versioned plan ready for review" },
];

export function JobStageStepper({ currentStage }: { currentStage: SolverStage }) {
  const currentIdx = STAGES.findIndex((s) => s.key === currentStage);

  return (
    <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5" aria-label="Optimization workflow stages">
      {STAGES.map((stage, idx) => {
        const done = idx < currentIdx || currentStage === "SUCCEEDED";
        const active = idx === currentIdx && currentStage !== "SUCCEEDED";

        return (
          <li
            key={stage.key}
            className={`rounded-[var(--radius-md)] border p-3 transition-colors duration-200 ${
              done
                ? "bg-[var(--color-success-bg)] border-[var(--color-success-border)]"
                : active
                  ? "bg-[var(--color-surface-sage)] border-[var(--color-sage)]"
                  : "bg-[var(--color-surface)] border-[var(--color-border)]"
            }`}
          >
            <div className="flex items-center gap-2">
              <span
                className={`w-5 h-5 rounded-full flex items-center justify-center text-[11px] font-semibold ${
                  done
                    ? "bg-[var(--color-success-text)] text-white"
                    : active
                      ? "bg-[var(--color-sage-strong)] text-white"
                      : "bg-[var(--color-surface-muted)] text-[var(--color-text-muted)]"
                }`}
              >
                {done ? (
                  <Check className="w-3 h-3" aria-hidden="true" />
                ) : active ? (
                  <Loader2 className="w-3 h-3 animate-spin" aria-hidden="true" />
                ) : (
                  idx + 1
                )}
              </span>
              <span className="text-xs font-semibold text-[var(--color-text-primary)]">
                {stage.label}
              </span>
            </div>
            <p className="mt-1.5 text-[11px] leading-snug text-[var(--color-text-secondary)]">
              {stage.detail}
            </p>
          </li>
        );
      })}
    </ol>
  );
}
