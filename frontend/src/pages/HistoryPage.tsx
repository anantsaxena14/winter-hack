import { CheckCircle2, Clock, RotateCcw } from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { HistorySkeleton } from "@/components/Skeletons";
import { usePlans } from "@/hooks/useSeatingApi";

export function HistoryPage({
  eventId,
  acceptedPlanVersion,
  onAcceptPlan,
  isAccepting,
}: {
  eventId: string | null;
  acceptedPlanVersion: number | null;
  onAcceptPlan: (planVersion: number) => void;
  isAccepting: boolean;
}) {
  const { data: plans = [], isLoading } = usePlans(eventId);

  if (!eventId) {
    return (
      <Card className="text-sm text-[var(--color-text-secondary)]">
        Create or select a wedding event first to inspect plan version history.
      </Card>
    );
  }

  if (isLoading) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Seating History & Change Comparison" subtitle="Compare plan versions and roll back safely." />
        <HistorySkeleton />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title={`Seating History & Change Comparison (${plans.length})`}
        subtitle="Versioned plans are immutable snapshots. Review disruption metrics before promoting or rolling back."
      />

      {plans.length === 0 ? (
        <Card className="text-sm text-[var(--color-text-secondary)]">
          No optimization plans generated yet for this event.
        </Card>
      ) : (
        <div className="space-y-4">
          {plans.map((plan) => {
            const isAccepted = plan.plan_version === acceptedPlanVersion;
            const canPromote =
              !isAccepted &&
              (plan.solver_status === "OPTIMAL" || plan.solver_status === "FEASIBLE") &&
              plan.mandatory_violations === 0;

            return (
              <Card key={plan.plan_version} className="space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h2 className="font-editorial text-lg font-semibold">
                      Plan Version v{plan.plan_version}
                    </h2>
                    <Badge
                      tone={isAccepted ? "success" : plan.solver_status === "INFEASIBLE" ? "danger" : "neutral"}
                      icon={isAccepted ? <CheckCircle2 className="w-3 h-3" /> : undefined}
                    >
                      {isAccepted ? "Accepted Plan" : plan.status}
                    </Badge>
                    <Badge tone="sage">{plan.reoptimization_tier || plan.mode}</Badge>
                    <Badge tone="info">{plan.solver_status}</Badge>
                  </div>
                  <span className="text-xs text-[var(--color-text-muted)] flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" /> Base Event v{plan.base_event_version} · {(plan.execution_ms / 1000).toFixed(2)}s
                  </span>
                </div>

                {plan.change_summary ? (
                  <p className="text-xs text-[var(--color-text-secondary)]">{plan.change_summary}</p>
                ) : null}

                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
                  <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                    <p className="text-[var(--color-text-muted)]">Satisfaction</p>
                    <p className="mt-0.5 font-semibold text-sm tabular-nums">{plan.satisfaction_score}%</p>
                  </div>
                  <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                    <p className="text-[var(--color-text-muted)]">Preserved</p>
                    <p className="mt-0.5 font-semibold text-sm tabular-nums">{plan.disruption_metrics.preserved_pct}%</p>
                  </div>
                  <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                    <p className="text-[var(--color-text-muted)]">Moved Guests</p>
                    <p className="mt-0.5 font-semibold text-sm tabular-nums">{plan.disruption_metrics.moved_guests}</p>
                  </div>
                  <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                    <p className="text-[var(--color-text-muted)]">Newly Seated</p>
                    <p className="mt-0.5 font-semibold text-sm tabular-nums">+{plan.disruption_metrics.newly_assigned}</p>
                  </div>
                  <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                    <p className="text-[var(--color-text-muted)]">Removed</p>
                    <p className="mt-0.5 font-semibold text-sm tabular-nums">-{plan.disruption_metrics.removed_guests}</p>
                  </div>
                </div>

                {canPromote ? (
                  <div className="flex justify-end">
                    <Button
                      variant="secondary"
                      size="sm"
                      loading={isAccepting}
                      loadingText={`Restoring v${plan.plan_version}...`}
                      icon={<RotateCcw className="w-3.5 h-3.5" />}
                      onClick={() => onAcceptPlan(plan.plan_version)}
                    >
                      Accept / Roll Back to v{plan.plan_version}
                    </Button>
                  </div>
                ) : null}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
