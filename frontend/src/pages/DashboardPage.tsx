import { useState } from "react";
import {
  Armchair,
  CheckCircle2,
  Clock,
  LayoutGrid,
  Play,
  ShieldCheck,
  Sparkles,
  UserCheck,
  UserMinus,
  Users,
  UserX,
} from "lucide-react";
import { JobStageStepper } from "@/components/JobStageStepper";
import { Badge, Button, Card, SectionHeader, StatCard } from "@/components/Primitives";
import { DashboardSkeleton } from "@/components/Skeletons";
import type { EventSummaryDto, OptimizationJobDto, PlanMode } from "@/types/api";
import type { AppRoute } from "@/types/ui";

interface DashboardPageProps {
  summary: EventSummaryDto | undefined;
  activeJob: OptimizationJobDto | undefined;
  isLoading: boolean;
  showSkeletons: boolean;
  onNavigate: (route: AppRoute) => void;
  onGeneratePlan: (mode: PlanMode, allowPartial: boolean) => void;
  isLaunching: boolean;
}

export function DashboardPage({
  summary,
  activeJob,
  isLoading,
  showSkeletons,
  onNavigate,
  onGeneratePlan,
  isLaunching,
}: DashboardPageProps) {
  const [mode, setMode] = useState<PlanMode>("INITIAL");
  const [allowPartial, setAllowPartial] = useState(false);

  if (showSkeletons || isLoading || !summary) {
    return <DashboardSkeleton />;
  }

  const { event, metrics, active_plan } = summary;
  const stage = activeJob?.status ?? (active_plan ? "SUCCEEDED" : "QUEUED");

  return (
    <div className="space-y-6">
      <SectionHeader
        title={event.name}
        subtitle={`${event.venue} · ${event.event_date} · Event v${event.event_version} · ${
          event.accepted_plan_version ? `Active Plan v${event.accepted_plan_version}` : "No accepted plan yet"
        }`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Optimization mode"
              value={mode}
              onChange={(e) => setMode(e.target.value as PlanMode)}
              className="h-9 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] px-2.5 text-xs font-medium"
            >
              <option value="INITIAL">Initial Optimize</option>
              <option value="INCREMENTAL">Incremental Reoptimize</option>
              <option value="FULL">Full Reoptimize</option>
            </select>

            <label className="inline-flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)] px-2">
              <input
                type="checkbox"
                checked={allowPartial}
                onChange={(e) => setAllowPartial(e.target.checked)}
                className="accent-[var(--color-sage-strong)]"
              />
              Partial-plan mode
            </label>

            <Button variant="secondary" onClick={() => onNavigate("planner")}>
              Open Planner
            </Button>
            <Button
              icon={<Play className="w-4 h-4" />}
              onClick={() => onGeneratePlan(mode, allowPartial)}
              disabled={isLaunching}
            >
              {isLaunching ? "Starting..." : "Generate / Update Seating Plan"}
            </Button>
          </div>
        }
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total Guests" value={metrics.total_guests} detail="All guest records in event" icon={<Users className="w-4 h-4" />} />
        <StatCard label="Confirmed Guests" value={metrics.confirmed_guests} detail="Eligible for active seating" tone="success" icon={<UserCheck className="w-4 h-4" />} />
        <StatCard label="Pending RSVPs" value={metrics.pending_rsvps} detail="Awaiting RSVP confirmation" tone="warning" icon={<Clock className="w-4 h-4" />} />
        <StatCard label="Cancelled Guests" value={metrics.cancelled_guests} detail="Excluded by solver automatically" icon={<UserX className="w-4 h-4" />} />

        <StatCard label="Total Tables" value={metrics.total_tables} detail="Configured across venue zones" icon={<LayoutGrid className="w-4 h-4" />} />
        <StatCard label="Available Seats" value={metrics.available_seats} detail={`${metrics.available_seats - metrics.assigned_guests} unallocated capacity`} tone="sage" icon={<Armchair className="w-4 h-4" />} />
        <StatCard label="Assigned Guests" value={metrics.assigned_guests} detail={active_plan ? `In Plan v${active_plan.plan_version}` : "Run solver to assign"} tone="success" icon={<CheckCircle2 className="w-4 h-4" />} />
        <StatCard label="Unassigned Guests" value={metrics.unassigned_guests} detail={metrics.unassigned_guests === 0 ? "All confirmed guests seated" : "Needs optimization"} tone={metrics.unassigned_guests > 0 ? "warning" : "success"} icon={<UserMinus className="w-4 h-4" />} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg font-semibold">Solver Health</h2>
            <Badge tone={metrics.mandatory_violations === 0 ? "success" : "danger"} icon={<CheckCircle2 className="w-3.5 h-3.5" />}>
              {metrics.optimization_status}
            </Badge>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-sage)] border border-[var(--color-sage-soft)]">
              <p className="text-xs text-[var(--color-text-secondary)] flex items-center gap-1">
                <Sparkles className="w-3.5 h-3.5" /> Satisfaction
              </p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{metrics.satisfaction_score}%</p>
            </div>
            <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-success-bg)] border border-[var(--color-success-border)]">
              <p className="text-xs text-[var(--color-success-text)] flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5" /> Hard Violations
              </p>
              <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--color-success-text)]">
                {metrics.mandatory_violations}
              </p>
            </div>
          </div>
        </Card>

        <Card className="lg:col-span-2 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg font-semibold">Recent Seating Changes</h2>
            <Button variant="ghost" size="sm" onClick={() => onNavigate("history")}>
              View Version History
            </Button>
          </div>
          {active_plan ? (
            <ul className="space-y-2 text-sm">
              <li className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                Plan v{active_plan.plan_version} ({active_plan.mode}) solved in{" "}
                <strong>{(active_plan.execution_ms / 1000).toFixed(2)}s</strong> with status{" "}
                <strong>{active_plan.solver_status}</strong>.
              </li>
              <li className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                Preserved <strong>{active_plan.disruption_metrics.preserved_pct}%</strong> of existing assignments (moved{" "}
                {active_plan.disruption_metrics.moved_guests}, newly assigned {active_plan.disruption_metrics.newly_assigned}, removed{" "}
                {active_plan.disruption_metrics.removed_guests}).
              </li>
            </ul>
          ) : (
            <p className="text-sm text-[var(--color-text-secondary)] p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
              No seating plan has been accepted for this event yet. Click{" "}
              <strong>Generate / Update Seating Plan</strong> to run OR-Tools CP-SAT.
            </p>
          )}
        </Card>
      </div>

      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-editorial text-lg font-semibold">Optimization Job Pipeline</h2>
            <p className="text-xs text-[var(--color-text-secondary)]">
              {activeJob ? activeJob.stage_message : "Trigger optimization to observe real workflow stages."}
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => onNavigate("results")}>
            Inspect Results
          </Button>
        </div>
        <JobStageStepper currentStage={stage} />
      </Card>
    </div>
  );
}
