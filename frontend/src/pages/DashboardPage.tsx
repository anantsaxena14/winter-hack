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
import { PREVIEW_RECENT_CHANGES } from "@/features/preview/samplePreviewData";
import type { AppRoute, PreviewEvent } from "@/types/ui";

interface DashboardPageProps {
  event: PreviewEvent;
  showSkeletons: boolean;
  onNavigate: (route: AppRoute) => void;
  onGeneratePlan: () => void;
}

export function DashboardPage({
  event,
  showSkeletons,
  onNavigate,
  onGeneratePlan,
}: DashboardPageProps) {
  if (showSkeletons) {
    return <DashboardSkeleton />;
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title={event.name}
        subtitle={`${event.venue} · ${event.date} · Active Plan v${event.activePlanVersion}`}
        actions={
          <>
            <Button variant="secondary" onClick={() => onNavigate("planner")}>
              Open Interactive Planner
            </Button>
            <Button icon={<Play className="w-4 h-4" />} onClick={onGeneratePlan}>
              Generate / Update Seating Plan
            </Button>
          </>
        }
      />

      {/* All 12 Dashboard Metrics in clean 4-column responsive rows */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Total Guests"
          value={event.totalGuests}
          detail="Across all family & friend groups"
          icon={<Users className="w-4 h-4" />}
        />
        <StatCard
          label="Confirmed Guests"
          value={event.confirmedGuests}
          detail="Eligible for active seating"
          tone="success"
          icon={<UserCheck className="w-4 h-4" />}
        />
        <StatCard
          label="Pending RSVPs"
          value={event.pendingGuests}
          detail="Awaiting response before cut-off"
          tone="warning"
          icon={<Clock className="w-4 h-4" />}
        />
        <StatCard
          label="Cancelled Guests"
          value={event.cancelledGuests}
          detail="Excluded automatically by solver"
          icon={<UserX className="w-4 h-4" />}
        />

        <StatCard
          label="Total Tables"
          value={event.totalTables}
          detail="Configured across venue zones"
          icon={<LayoutGrid className="w-4 h-4" />}
        />
        <StatCard
          label="Available Seats"
          value={event.availableSeats}
          detail={`${event.availableSeats - event.assignedGuests} spare seats for late RSVPs`}
          tone="sage"
          icon={<Armchair className="w-4 h-4" />}
        />
        <StatCard
          label="Assigned Guests"
          value={event.assignedGuests}
          detail="Placed in Plan v3"
          tone="success"
          icon={<CheckCircle2 className="w-4 h-4" />}
        />
        <StatCard
          label="Unassigned Guests"
          value={event.unassignedGuests}
          detail={event.unassignedGuests === 0 ? "All confirmed guests seated" : "Needs review or reoptimize"}
          tone={event.unassignedGuests > 0 ? "warning" : "success"}
          icon={<UserMinus className="w-4 h-4" />}
        />
      </div>

      {/* Satisfaction, Violations, Optimization Status + Recent Changes */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg font-semibold">Solver Health</h2>
            <Badge tone="success" icon={<CheckCircle2 className="w-3.5 h-3.5" />}>
              {event.optimizationStatus}
            </Badge>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-sage)] border border-[var(--color-sage-soft)]">
              <p className="text-xs text-[var(--color-text-secondary)] flex items-center gap-1">
                <Sparkles className="w-3.5 h-3.5" /> Satisfaction
              </p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{event.satisfactionScore}%</p>
            </div>
            <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-success-bg)] border border-[var(--color-success-border)]">
              <p className="text-xs text-[var(--color-success-text)] flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5" /> Hard Violations
              </p>
              <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--color-success-text)]">
                {event.mandatoryViolations}
              </p>
            </div>
          </div>
          <p className="text-xs text-[var(--color-text-secondary)]">
            Every mandatory wheelchair, separation, and capacity rule is verified independently after solving.
          </p>
        </Card>

        <Card className="lg:col-span-2 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg font-semibold">Recent Seating Changes</h2>
            <Button variant="ghost" size="sm" onClick={() => onNavigate("history")}>
              View Version History
            </Button>
          </div>
          <ul className="space-y-2">
            {PREVIEW_RECENT_CHANGES.map((change, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2.5 p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)] text-sm text-[var(--color-text-primary)]"
              >
                <CheckCircle2 className="w-4 h-4 text-[var(--color-sage-strong)] shrink-0 mt-0.5" />
                <span>{change}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-editorial text-lg font-semibold">Latest Optimization Pipeline</h2>
            <p className="text-xs text-[var(--color-text-secondary)]">
              Live stage progression reported by AWS Step Functions (no fake percentage bars).
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => onNavigate("results")}>
            Inspect Diagnostics
          </Button>
        </div>
        <JobStageStepper currentStage="SUCCEEDED" />
      </Card>
    </div>
  );
}
