import { Rosette, Palace } from "@/components/art";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  Armchair,
  CalendarPlus,
  CheckCircle2,
  Clock,
  LayoutGrid,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
  UserCheck,
  UserMinus,
  Users,
  UserX,
} from "lucide-react";
import { motion } from "motion/react";
import { JobStageStepper } from "@/components/JobStageStepper";
import { Badge, Button, Card, SectionHeader, StatCard } from "@/components/Primitives";
import { DashboardSkeleton } from "@/components/Skeletons";
import type { EventSummaryDto, OptimizationJobDto, PlanMode } from "@/types/api";
import type { AppRoute } from "@/types/ui";

interface DashboardPageProps {
  organizerName?: string;
  eventsCount: number;
  summary: EventSummaryDto | undefined;
  activeJob: OptimizationJobDto | undefined;
  isLoading: boolean;
  error: Error | null;
  isRetrying: boolean;
  onRetry: () => void;
  onCreateFirstEvent: () => void;
  onNavigate: (route: AppRoute) => void;
  onGeneratePlan: (mode: PlanMode, allowPartial: boolean) => void;
  isLaunching: boolean;
}

const ONBOARDING_STEPS = [
  {
    step: "1",
    title: "Create an event",
    description: "Set your wedding title, date, venue, and target guest capacity.",
  },
  {
    step: "2",
    title: "Add guests & configure venue",
    description: "Import your guest list, note accessibility or warmth needs, and arrange tables.",
  },
  {
    step: "3",
    title: "Generate an optimized plan",
    description: "Run the CP-SAT solver to balance family cohesion, comfort, and hard rules.",
  },
  {
    step: "4",
    title: "Finalize & send invitations",
    description: "Review and lock the seating plan, then dispatch personalized SES invitations.",
  },
];

export function DashboardPage({
  organizerName,
  eventsCount,
  summary,
  activeJob,
  isLoading,
  error,
  isRetrying,
  onRetry,
  onCreateFirstEvent,
  onNavigate,
  onGeneratePlan,
  isLaunching,
}: DashboardPageProps) {
  const [mode, setMode] = useState<PlanMode>("INITIAL");
  const [allowPartial, setAllowPartial] = useState(false);

  const lifecycleState = summary?.seating_lifecycle?.state;
  useEffect(() => {
    if (lifecycleState === "FINALIZED_CHANGES_PENDING") {
      setMode("INCREMENTAL");
    } else if (lifecycleState === "NO_PLAN" || lifecycleState === "DRAFT") {
      setMode("INITIAL");
    }
  }, [lifecycleState, summary?.event?.event_id]);

  if (isLoading) {
    return <DashboardSkeleton />;
  }

  if (error) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, ease: "easeOut" }}
        className="max-w-xl mx-auto py-8"
      >
        <Card className="space-y-4 border-[var(--color-danger-border)]">
          <div className="flex items-start gap-3">
            <div className="p-2 rounded-[var(--radius-sm)] bg-[var(--color-danger-bg)] text-[var(--color-danger-text)] shrink-0">
              <AlertCircle className="w-5 h-5" aria-hidden="true" />
            </div>
            <div className="space-y-1">
              <h1 className="font-editorial text-xl font-semibold text-[var(--color-text-primary)]">
                Unable to load dashboard
              </h1>
              <p className="text-sm text-[var(--color-text-secondary)]">
                {error.message || "We could not retrieve your wedding events right now. Please check your connection and try again."}
              </p>
            </div>
          </div>
          <div className="flex justify-end">
            <Button
              variant="primary"
              icon={<RefreshCw className="w-4 h-4" />}
              loading={isRetrying}
              loadingText="Retrying..."
              onClick={onRetry}
            >
              Retry
            </Button>
          </div>
        </Card>
      </motion.div>
    );
  }

  if (eventsCount === 0 || !summary) {
    const cleanName = organizerName?.trim() || "Organizer";
    return (
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.24, ease: "easeOut" }}
        className="max-w-4xl mx-auto space-y-6 py-4"
      >
        <section data-theme="ceremonial" className="relative isolate overflow-hidden rounded-xl border border-gold bg-primary p-7 text-paper">
          <div className="pointer-events-none absolute inset-2 rounded-lg border border-gold-light/35" />
          <Palace className="pointer-events-none absolute right-0 bottom-0 hidden h-full w-auto md:block" />
          <div className="relative space-y-3 md:max-w-[52%]">
            <div className="text-xs font-black uppercase tracking-widest text-gold-light">✦ Your Wedding Planning Book</div>
            <h1 className="font-display text-4xl font-bold">Welcome, {cleanName}</h1>
            <p>Every guest deserves a perfect place. Create your first event to start planning.</p>
          </div>
          <div className="relative pt-4">
            <Button
              variant="secondary"
              size="lg"
              icon={<CalendarPlus className="w-4 h-4" />}
              onClick={onCreateFirstEvent}
            >
              Create Your First Event
            </Button>
          </div>
        </section>

        <section aria-label="How Shaadi Seating Solver works" className="space-y-3">
          <h2 className="font-editorial text-lg font-semibold text-[var(--color-text-primary)] px-1">
            How it works
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {ONBOARDING_STEPS.map((item) => (
              <Card key={item.step} className="space-y-2 bg-[var(--color-surface)]">
                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-[var(--color-surface-sage)] border border-[var(--color-sage-soft)] text-xs font-semibold text-[var(--color-sage-strong)]">
                  {item.step}
                </span>
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">{item.title}</h3>
                <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">{item.description}</p>
              </Card>
            ))}
          </div>
        </section>
      </motion.div>
    );
  }

  const { event, metrics, active_plan, seating_lifecycle } = summary;
  const stage = activeJob?.status ?? (active_plan ? "SUCCEEDED" : "QUEUED");
  const isFinalizedLocked = seating_lifecycle?.state === "FINALIZED_LOCKED";
  const hasPendingSeatingChanges = seating_lifecycle?.state === "FINALIZED_CHANGES_PENDING";

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2 text-xs font-black tracking-[.18em] text-emerald uppercase">
        <Rosette className="size-4" /> Wedding Workspace
      </div>
      <SectionHeader
        title="Wedding Dashboard"
        subtitle="A thoughtful overview of your wedding, guests, and seating."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {isFinalizedLocked ? (
              <>
                <Badge tone="success" icon={<CheckCircle2 className="w-3.5 h-3.5" />}>
                  Finalized · Plan v{event.accepted_plan_version}
                </Badge>
                <Button variant="secondary" onClick={() => onNavigate("planner")}>
                  Open Planner
                </Button>
                <Button variant="secondary" onClick={() => onNavigate("results")}>
                  View Plan Details
                </Button>
              </>
            ) : (
              <>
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
                  loading={isLaunching}
                  loadingText="Generating plan..."
                  onClick={() => onGeneratePlan(mode, allowPartial)}
                >
                  {hasPendingSeatingChanges ? "Reoptimize Seating" : "Generate Seating Plan"}
                </Button>
              </>
            )}
          </div>
        }
      />

      <section data-theme="ceremonial" className="relative isolate overflow-hidden rounded-xl border border-gold bg-primary px-5 py-6 text-paper sm:px-7">
              <div className="pointer-events-none absolute inset-2 rounded-lg border border-gold-light/35"/><Rosette className="pointer-events-none absolute -top-32 right-[29%] size-[310px] text-gold-light/10"/>
              <Palace className="pointer-events-none absolute right-0 bottom-0 hidden h-full w-auto sm:block"/>
        <div className="relative z-10 sm:max-w-[59%]">
          <div className="mb-2 tracking-[.18em] text-xs font-black uppercase text-gold-light">✦ Current Wedding Event</div>
          <h2 className="font-display text-4xl leading-none font-bold lg:text-[42px]">{event.name}</h2>
          <p className="mt-3">{event.event_date} · {event.venue}</p>
          <p className="mt-2 text-gold-light">Event v{event.event_version} · {event.accepted_plan_version ? `Finalized Plan v${event.accepted_plan_version}` : "No finalized plan yet"}</p>
        </div>
      </section>

      {isFinalizedLocked ? (
        <Card className="bg-[var(--color-success-bg)] border-[var(--color-success-border)] text-xs text-[var(--color-success-text)] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <p>
            <strong>Plan v{event.accepted_plan_version} is finalized.</strong> Reoptimization is paused until you edit
            guests, RSVPs, families, tables, locks, or constraints (email updates do not unlock or invalidate seating).
          </p>
          <Button variant="secondary" size="sm" onClick={() => onNavigate("events")}>
            Manage Plans on Events
          </Button>
        </Card>
      ) : null}

      {hasPendingSeatingChanges ? (
        <Card className="bg-[var(--color-warning-bg)] border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-start gap-2">
            <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <p className="font-semibold">Seating configuration changed since Plan v{event.accepted_plan_version}</p>
              <p className="mt-0.5">
                {seating_lifecycle?.message} Your previously finalized plan remains active until you accept a replacement.
              </p>
            </div>
          </div>
          <Button
            size="sm"
            loading={isLaunching}
            loadingText="Generating plan..."
            onClick={() => onGeneratePlan("INCREMENTAL", allowPartial)}
          >
            Update Seating Plan
          </Button>
        </Card>
      ) : null}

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
