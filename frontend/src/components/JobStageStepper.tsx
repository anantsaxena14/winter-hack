import { AlertCircle, Check, Loader2 } from "lucide-react";
import type { JobStatus } from "@/types/api";

const STAGES: { key: JobStatus; label: string; detail: string }[] = [
  { key: "QUEUED", label: "Queued", detail: "Snapshot locked at event version" },
  { key: "VALIDATING", label: "Validating", detail: "Schema and relationship graph check" },
  { key: "PRECHECK", label: "Pre-check", detail: "Capacity & accessibility feasibility" },
  { key: "SOLVING", label: "CP-SAT Solver", detail: "Optimizing seating & disruption" },
  { key: "VERIFYING", label: "Verifying", detail: "Independent hard-constraint audit" },
  { key: "SUCCEEDED", label: "Persisted", detail: "Candidate plan ready for review" },
];

export function JobStageStepper({ currentStage }: { currentStage: JobStatus }) {
  const isTerminalError =
    currentStage === "INFEASIBLE" || currentStage === "FAILED" || currentStage === "STALE";
  const currentIdx = STAGES.findIndex((s) => s.key === currentStage);

  return (
    <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5" aria-label="Optimization workflow stages">
      {STAGES.map((stage, idx) => {
        const done =
          currentStage === "SUCCEEDED" || (currentIdx > idx && !isTerminalError);
        const active = idx === currentIdx && currentStage !== "SUCCEEDED" && !isTerminalError;
        const haltedHere = isTerminalError && idx === (currentStage === "INFEASIBLE" ? 2 : 4);

        return (
          <li
            key={stage.key}
            className={`rounded-[var(--radius-md)] border p-3 transition-colors duration-200 ${
              haltedHere
                ? "bg-[var(--color-danger-bg)] border-[var(--color-danger-border)]"
                : done
                  ? "bg-[var(--color-success-bg)] border-[var(--color-success-border)]"
                  : active
                    ? "bg-[var(--color-surface-sage)] border-[var(--color-sage)]"
                    : "bg-[var(--color-surface)] border-[var(--color-border)]"
            }`}
          >
            <div className="flex items-center gap-2">
              <span
                className={`w-5 h-5 rounded-full flex items-center justify-center text-[11px] font-semibold ${
                  haltedHere
                    ? "bg-[var(--color-danger-text)] text-white"
                    : done
                      ? "bg-[var(--color-success-text)] text-white"
                      : active
                        ? "bg-[var(--color-sage-strong)] text-white"
                        : "bg-[var(--color-surface-muted)] text-[var(--color-text-muted)]"
                }`}
              >
                {haltedHere ? (
                  <AlertCircle className="w-3 h-3" aria-hidden="true" />
                ) : done ? (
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
