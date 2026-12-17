import { useState } from "react";
import { CheckCircle2, Plus, ShieldAlert, SlidersHorizontal } from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { PREVIEW_CONSTRAINTS } from "@/features/preview/samplePreviewData";

export function ConstraintsPage() {
  const [weights, setWeights] = useState<Record<string, number>>({
    "C-4": 85,
    "C-5": 90,
    "C-6": 95,
  });

  const mandatory = PREVIEW_CONSTRAINTS.filter((c) => c.category === "MANDATORY");
  const preferences = PREVIEW_CONSTRAINTS.filter((c) => c.category === "PREFERENCE");

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Constraints & Preferences"
        subtitle="Mandatory rules are never silently violated. Soft preferences guide satisfaction and stability weights."
        actions={<Button icon={<Plus className="w-4 h-4" />}>Add Constraint</Button>}
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg font-semibold flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-[var(--color-danger-text)]" />
              Mandatory Hard Constraints
            </h2>
            <Badge tone="danger">Strict · Never Relaxed Automatically</Badge>
          </div>

          <div className="space-y-3">
            {mandatory.map((c) => (
              <div
                key={c.id}
                className="p-3.5 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface-muted)]/60 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-[var(--color-text-primary)]">
                    {c.title}
                  </span>
                  <Badge tone="success" icon={<CheckCircle2 className="w-3 h-3" />}>
                    Verified
                  </Badge>
                </div>
                <p className="text-xs text-[var(--color-text-secondary)]">{c.description}</p>
              </div>
            ))}
          </div>
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg font-semibold flex items-center gap-2">
              <SlidersHorizontal className="w-4 h-4 text-[var(--color-sage-strong)]" />
              Weighted Soft Preferences
            </h2>
            <Badge tone="sage">Configurable Weights (0–100)</Badge>
          </div>

          <div className="space-y-4">
            {preferences.map((c) => {
              const weight = weights[c.id] ?? c.weight ?? 50;
              return (
                <div
                  key={c.id}
                  className="p-3.5 rounded-[var(--radius-sm)] border border-[var(--color-border)] space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-[var(--color-text-primary)]">
                      {c.title}
                    </span>
                    <span className="text-xs font-semibold tabular-nums text-[var(--color-sage-strong)]">
                      Weight: {weight}
                    </span>
                  </div>
                  <p className="text-xs text-[var(--color-text-secondary)]">{c.description}</p>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={weight}
                    aria-label={`${c.title} weight`}
                    onChange={(e) =>
                      setWeights((prev) => ({ ...prev, [c.id]: Number(e.target.value) }))
                    }
                    className="w-full accent-[var(--color-sage-strong)] cursor-pointer"
                  />
                </div>
              );
            })}
          </div>
        </Card>
      </div>
    </div>
  );
}
