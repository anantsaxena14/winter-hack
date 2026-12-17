import { CheckCircle2, Clock, RotateCcw } from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { HistorySkeleton } from "@/components/Skeletons";
import { PREVIEW_PLAN_HISTORY } from "@/features/preview/samplePreviewData";

export function HistoryPage({ showSkeletons }: { showSkeletons: boolean }) {
  if (showSkeletons) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Seating History & Change Comparison" subtitle="Compare plan versions, preview diffs, and roll back safely." />
        <HistorySkeleton />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Seating History & Change Comparison"
        subtitle="Versioned plans are never overwritten silently. Review disruption metrics before accepting or rolling back."
      />

      <div className="space-y-4">
        {PREVIEW_PLAN_HISTORY.map((plan) => (
          <Card key={plan.version} className="space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div className="flex items-center gap-2.5 flex-wrap">
                <h2 className="font-editorial text-lg font-semibold">Plan Version v{plan.version}</h2>
                <Badge tone={plan.isActive ? "success" : "neutral"} icon={plan.isActive ? <CheckCircle2 className="w-3 h-3" /> : undefined}>
                  {plan.isActive ? "Accepted Plan" : "Archived"}
                </Badge>
                <Badge tone="sage">{plan.mode}</Badge>
                <Badge tone="info">{plan.solverStatus}</Badge>
              </div>
              <span className="text-xs text-[var(--color-text-muted)] flex items-center gap-1">
                <Clock className="w-3.5 h-3.5" /> {plan.createdAt} · {(plan.executionMs / 1000).toFixed(2)}s
              </span>
            </div>

            <p className="text-sm text-[var(--color-text-secondary)]">{plan.summary}</p>

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
              <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                <p className="text-[var(--color-text-muted)]">Satisfaction</p>
                <p className="mt-0.5 font-semibold text-sm tabular-nums">{plan.satisfactionScore}%</p>
              </div>
              <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                <p className="text-[var(--color-text-muted)]">Preserved</p>
                <p className="mt-0.5 font-semibold text-sm tabular-nums">{plan.preservedPct}%</p>
              </div>
              <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                <p className="text-[var(--color-text-muted)]">Moved Guests</p>
                <p className="mt-0.5 font-semibold text-sm tabular-nums">{plan.movedGuests}</p>
              </div>
              <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                <p className="text-[var(--color-text-muted)]">Newly Seated</p>
                <p className="mt-0.5 font-semibold text-sm tabular-nums">+{plan.newlyAssigned}</p>
              </div>
              <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                <p className="text-[var(--color-text-muted)]">Cancelled Out</p>
                <p className="mt-0.5 font-semibold text-sm tabular-nums">-{plan.removedGuests}</p>
              </div>
            </div>

            {!plan.isActive ? (
              <div className="flex justify-end">
                <Button variant="secondary" size="sm" icon={<RotateCcw className="w-3.5 h-3.5" />}>
                  Preview &amp; Roll Back to v{plan.version}
                </Button>
              </div>
            ) : null}
          </Card>
        ))}
      </div>
    </div>
  );
}
