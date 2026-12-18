import { AlertCircle, CheckCircle2, Clock, ShieldCheck, Sparkles, TriangleAlert } from "lucide-react";
import { useGuests, useTables } from "@/hooks/useSeatingApi";
import { JobStageStepper } from "@/components/JobStageStepper";
import { Badge, Button, Card, SectionHeader, StatCard } from "@/components/Primitives";
import type { OptimizationJobDto, SeatingPlanDto } from "@/types/api";
import type { AppRoute } from "@/types/ui";

interface ResultsPageProps {
  job: OptimizationJobDto | undefined;
  candidatePlan: SeatingPlanDto | undefined;
  acceptedPlanVersion: number | null;
  acceptedPlan: SeatingPlanDto | null;
  eventId: string | null;
  onAcceptPlan: (planVersion: number) => void;
  isAccepting: boolean;
  onNavigate: (route: AppRoute) => void;
}

function ChangePreview({ eventId, before, after }: {
  eventId: string;
  before: SeatingPlanDto;
  after: SeatingPlanDto;
}) {
  const { data: guests } = useGuests(eventId);
  const { data: tables } = useTables(eventId);
  const names = new Map(guests?.map(g => [g.guest_id, g.name]));
  const labels = new Map(tables?.map(t => [t.table_id, t.name]));
  const ids = [...new Set([...Object.keys(before.assignments), ...Object.keys(after.assignments)])]
    .filter(id => before.assignments[id] !== after.assignments[id]);
  if (!ids.length) return <p className="text-sm">No seat changes from the accepted plan.</p>;
  return (
    <details open className="pt-2 text-sm">
      <summary className="cursor-pointer font-semibold">
        {ids.length} guest changes from accepted plan v{before.plan_version}
      </summary>
      <div className="max-h-64 overflow-auto mt-2">
        <table className="w-full text-left">
          <thead><tr><th>Guest</th><th>Current table</th><th>Proposed table</th></tr></thead>
          <tbody>{ids.map(id => {
            const from = before.assignments[id];
            const to = after.assignments[id];
            return (
              <tr key={id} className="border-t border-[var(--color-border)]">
                <td className="py-2">{names.get(id) ?? id}</td>
                <td>{from ? labels.get(from) ?? from : "New"}</td>
                <td>{to ? labels.get(to) ?? to : "No seat"}</td>
              </tr>
            );
          })}</tbody>
        </table>
      </div>
    </details>
  );
}

export function ResultsPage({
  job,
  candidatePlan,
  acceptedPlanVersion,
  acceptedPlan,
  eventId,
  onAcceptPlan,
  isAccepting,
  onNavigate,
}: ResultsPageProps) {
  const stage = job?.status ?? (candidatePlan ? "SUCCEEDED" : "QUEUED");
  const isAccepted =
    candidatePlan !== undefined && acceptedPlanVersion === candidatePlan.plan_version;
  const canAccept =
    candidatePlan !== undefined &&
    !isAccepted &&
    (candidatePlan.solver_status === "OPTIMAL" || candidatePlan.solver_status === "FEASIBLE") &&
    candidatePlan.mandatory_violations === 0;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Optimization Results & Explainability"
        subtitle="Real Step Functions job status, CP-SAT bounds, disruption metrics, and infeasibility diagnostics."
        actions={
          <>
            <Button variant="secondary" onClick={() => onNavigate("planner")}>
              Inspect in Venue Planner
            </Button>
            {canAccept ? (
              <Button
                icon={<CheckCircle2 className="w-4 h-4" />}
                loading={isAccepting}
                loadingText={`Accepting v${candidatePlan.plan_version}...`}
                onClick={() => onAcceptPlan(candidatePlan.plan_version)}
              >
                {`Accept Plan v${candidatePlan.plan_version}`}
              </Button>
            ) : null}
          </>
        }
      />

      <Card className="space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div>
            <h2 className="font-editorial text-lg font-semibold">Workflow Execution Stage</h2>
            <p role="status" className="text-xs text-[var(--color-text-secondary)]">
              {job ? `${job.job_id} · ${job.stage_message}` : "Trigger optimization from the header or Dashboard."}
            </p>
          </div>
          {job ? (
            <Badge
              tone={
                job.status === "SUCCEEDED"
                  ? "success"
                  : job.status === "INFEASIBLE" || job.status === "FAILED" || job.status === "STALE"
                    ? "danger"
                    : "sage"
              }
            >
              {job.status}
            </Badge>
          ) : null}
        </div>
        <JobStageStepper currentStage={stage} />
      </Card>

      {job?.status === "STALE" ? (
        <Card className="bg-[var(--color-warning-bg)] border-[var(--color-warning-border)] space-y-2">
          <p className="text-sm font-semibold text-[var(--color-warning-text)] flex items-center gap-2">
            <TriangleAlert className="w-4 h-4" /> Stale Optimization Discarded
          </p>
          <p className="text-xs text-[var(--color-warning-text)]">
            {job.error_message || "The event was modified while the solver was running. Re-run optimization on the latest snapshot."}
          </p>
        </Card>
      ) : null}

      {job && !candidatePlan && (job.status === "FAILED" || job.status === "INFEASIBLE") ? (
        <Card><p role="alert">{job.error_message || job.diagnostics.join(" ") || job.stage_message}</p></Card>
      ) : null}

      {candidatePlan ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Solver Status"
              value={candidatePlan.solver_status}
              detail={isAccepted ? `Accepted Plan v${candidatePlan.plan_version}` : `Candidate Plan v${candidatePlan.plan_version}`}
              tone={candidatePlan.solver_status === "INFEASIBLE" ? "danger" : "success"}
              icon={<CheckCircle2 className="w-4 h-4" />}
            />
            <StatCard
              label="Satisfaction Score"
              value={`${candidatePlan.satisfaction_score}%`}
              detail={
                candidatePlan.satisfaction_before !== undefined && candidatePlan.satisfaction_before !== null
                  ? `Before: ${candidatePlan.satisfaction_before}% → After: ${candidatePlan.satisfaction_score}%`
                  : candidatePlan.objective_value !== null
                    ? `Obj ${candidatePlan.objective_value} / Bound ${candidatePlan.objective_bound}`
                    : "Weighted preference score"
              }
              tone="sage"
              icon={<Sparkles className="w-4 h-4" />}
            />
            <StatCard
              label="Mandatory Violations"
              value={candidatePlan.mandatory_violations}
              detail="Verified independently post-solve"
              tone={candidatePlan.mandatory_violations === 0 ? "success" : "danger"}
              icon={<ShieldCheck className="w-4 h-4" />}
            />
            <StatCard
              label="Seats Preserved"
              value={`${candidatePlan.disruption_metrics.preserved_pct}%`}
              detail={`${(candidatePlan.execution_ms / 1000).toFixed(2)}s · ${candidatePlan.disruption_metrics.moved_guests} moved · +${candidatePlan.disruption_metrics.newly_assigned} / -${candidatePlan.disruption_metrics.removed_guests}`}
              icon={<Clock className="w-4 h-4" />}
            />
          </div>

          {candidatePlan.change_summary ? (
            <Card className="bg-[var(--color-surface-sage)] border-[var(--color-sage-soft)] space-y-1">
              <p className="text-xs font-semibold text-[var(--color-sage-strong)]">
                Incremental Change Summary ({candidatePlan.reoptimization_tier || candidatePlan.mode})
              </p>
              <p className="text-sm text-[var(--color-text-primary)]">{candidatePlan.change_summary}</p>
              {eventId && acceptedPlan && canAccept ? (
                <ChangePreview eventId={eventId} before={acceptedPlan} after={candidatePlan} />
              ) : null}
              {candidatePlan.disruption_metrics.affected_table_ids.length > 0 ? (
                <p className="text-xs text-[var(--color-text-secondary)]">
                  Affected tables: {candidatePlan.disruption_metrics.affected_table_ids.join(", ")}
                </p>
              ) : null}
            </Card>
          ) : null}

          {candidatePlan.diagnostics.length > 0 || candidatePlan.suggested_resolutions.length > 0 ? (
            <Card className="bg-[var(--color-danger-bg)] border-[var(--color-danger-border)] space-y-3">
              <h2 className="font-editorial text-lg font-semibold text-[var(--color-danger-text)] flex items-center gap-2">
                <AlertCircle className="w-4 h-4" /> Conflict &amp; Infeasibility Explanation
              </h2>
              <ul className="list-disc pl-5 space-y-1 text-xs text-[var(--color-danger-text)]">
                {candidatePlan.diagnostics.map((d, i) => (
                  <li key={i}>{d}</li>
                ))}
              </ul>
              {candidatePlan.suggested_resolutions.length > 0 ? (
                <div className="pt-2 border-t border-[var(--color-danger-border)]">
                  <p className="text-xs font-semibold text-[var(--color-text-primary)] mb-1">
                    Actionable Suggestions (Mandatory rules are never relaxed automatically):
                  </p>
                  <ul className="list-disc pl-5 space-y-1 text-xs text-[var(--color-text-secondary)]">
                    {candidatePlan.suggested_resolutions.map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </Card>
          ) : null}

          {Object.keys(candidatePlan.unassigned_guests).length > 0 ? (
            <Card className="space-y-3">
              <h2 className="font-editorial text-lg font-semibold">
                Unassigned Guests in Partial-Plan Mode ({Object.keys(candidatePlan.unassigned_guests).length})
              </h2>
              <div className="space-y-1.5 text-xs">
                {Object.entries(candidatePlan.unassigned_guests).map(([gid, reason]) => (
                  <div key={gid} className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-warning-bg)] text-[var(--color-warning-text)]">
                    <strong>{gid}:</strong> {reason}
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
