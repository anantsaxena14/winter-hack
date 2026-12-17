import { CheckCircle2, Clock, ShieldCheck, Sparkles, TriangleAlert } from "lucide-react";
import { JobStageStepper } from "@/components/JobStageStepper";
import { Badge, Button, Card, SectionHeader, StatCard } from "@/components/Primitives";
import type { AppRoute } from "@/types/ui";

export function ResultsPage({ onNavigate }: { onNavigate: (route: AppRoute) => void }) {
  return (
    <div className="space-y-6">
      <SectionHeader
        title="Optimization Results & Explainability"
        subtitle="Solver execution breakdown, CP-SAT optimality bounds, and independent constraint verification."
        actions={
          <Button variant="secondary" onClick={() => onNavigate("planner")}>
            Inspect in Venue Planner
          </Button>
        }
      />

      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-editorial text-lg font-semibold">Execution Stage Log</h2>
          <Badge tone="success" icon={<CheckCircle2 className="w-3.5 h-3.5" />}>
            Status: OPTIMAL
          </Badge>
        </div>
        <JobStageStepper currentStage="SUCCEEDED" />
      </Card>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Satisfaction Score" value="93%" detail="Weighted soft preference attainment" tone="sage" icon={<Sparkles className="w-4 h-4" />} />
        <StatCard label="Mandatory Violations" value="0" detail="Independently verified post-solve" tone="success" icon={<ShieldCheck className="w-4 h-4" />} />
        <StatCard label="Solver Runtime" value="1.42s" detail="CP-SAT warm-started from Plan v2" icon={<Clock className="w-4 h-4" />} />
        <StatCard label="Existing Seats Preserved" value="97.4%" detail="Only 10 guests moved for 5 new RSVPs" tone="success" icon={<CheckCircle2 className="w-4 h-4" />} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="space-y-3">
          <h2 className="font-editorial text-lg font-semibold">Objective &amp; Preference Breakdown</h2>
          <div className="space-y-2.5 text-sm">
            {[
              { label: "Family Cohesion (Normalized)", score: "96%" },
              { label: "Elderly Warmth Placement", score: "98%" },
              { label: "VIP & Stage Proximity", score: "91%" },
              { label: "Existing Assignment Stability", score: "97%" },
            ].map((row) => (
              <div key={row.label} className="flex items-center justify-between py-2 border-b border-[var(--color-border)] last:border-b-0">
                <span className="text-[var(--color-text-secondary)]">{row.label}</span>
                <span className="font-semibold tabular-nums">{row.score}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card className="space-y-3">
          <h2 className="font-editorial text-lg font-semibold">Infeasibility &amp; Conflict Diagnostics Preview</h2>
          <p className="text-xs text-[var(--color-text-secondary)]">
            When an event cannot satisfy every hard constraint, the solver never relaxes rules silently—it surfaces exact causes and actionable options:
          </p>
          <div className="p-3.5 rounded-[var(--radius-sm)] bg-[var(--color-warning-bg)] border border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)] space-y-1.5">
            <p className="font-semibold flex items-center gap-1.5">
              <TriangleAlert className="w-4 h-4" /> Example Diagnostic (When Triggered)
            </p>
            <p>
              “8 confirmed wheelchair guests require accessible seating, but only 6 wheelchair positions are available in warm indoor zones. Suggested actions: enable 2 wheelchair slots at Cedar Indoor 4, or switch to partial-plan mode.”
            </p>
          </div>
        </Card>
      </div>
    </div>
  );
}
