import { Accessibility, Crown, Flame, Plus, TriangleAlert, Wind } from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { TableListSkeleton } from "@/components/Skeletons";
import { PREVIEW_TABLES, PREVIEW_ZONES } from "@/features/preview/samplePreviewData";

export function TablesPage({ showSkeletons }: { showSkeletons: boolean }) {
  if (showSkeletons) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Tables & Venue Zones" subtitle="Configure seating capacity, warmth, and accessibility." />
        <TableListSkeleton rows={6} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Tables & Venue Zones"
        subtitle="Configure table capacities, wheelchair slots, warmth ratings, and entrance draught exposure."
        actions={<Button icon={<Plus className="w-4 h-4" />}>Add Table</Button>}
      />

      <div className="flex flex-wrap gap-2">
        {PREVIEW_ZONES.map((zone) => (
          <Badge key={zone} tone="neutral">
            {zone}
          </Badge>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {PREVIEW_TABLES.map((t) => (
          <Card key={t.id} className="space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-semibold text-[var(--color-text-primary)]">{t.name}</h2>
                <p className="text-xs text-[var(--color-text-secondary)]">{t.zone}</p>
              </div>
              <Badge tone={t.isAvailable ? "success" : "danger"}>
                {t.isAvailable ? "Available" : "Unavailable"}
              </Badge>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                <p className="text-[var(--color-text-muted)]">Occupancy</p>
                <p className="mt-0.5 font-semibold text-sm tabular-nums">
                  {t.assignedGuestIds.length} / {t.capacity} seats
                </p>
              </div>
              <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                <p className="text-[var(--color-text-muted)]">Warmth Rating</p>
                <p className="mt-0.5 font-semibold text-sm flex items-center gap-1">
                  <Flame className="w-3.5 h-3.5 text-[var(--color-warning-text)]" />
                  {t.warmthRating} / 5
                </p>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              <Badge tone="info" icon={<Accessibility className="w-3 h-3" />}>
                {t.wheelchairCapacity} Wheelchair
              </Badge>
              <Badge tone={t.draughtExposure === "HIGH" ? "warning" : "neutral"} icon={<Wind className="w-3 h-3" />}>
                {t.draughtExposure} Draught
              </Badge>
              {t.isVipOnly ? (
                <Badge tone="sage" icon={<Crown className="w-3 h-3" />}>
                  VIP
                </Badge>
              ) : null}
            </div>

            {t.hasWarning ? (
              <div className="flex items-start gap-2 p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-warning-bg)] border border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)]">
                <TriangleAlert className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                <span>{t.hasWarning}</span>
              </div>
            ) : null}
          </Card>
        ))}
      </div>
    </div>
  );
}
