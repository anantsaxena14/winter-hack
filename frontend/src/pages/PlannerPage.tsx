import { useMemo, useState } from "react";
import {
  Accessibility,
  Flame,
  GitCompareArrows,
  Lock,
  Minus,
  Plus,
  RotateCcw,
  TriangleAlert,
  Users,
} from "lucide-react";
import { motion } from "motion/react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { PlannerSkeleton } from "@/components/Skeletons";
import { PREVIEW_GUESTS, PREVIEW_TABLES } from "@/features/preview/samplePreviewData";

export function PlannerPage({ showSkeletons }: { showSkeletons: boolean }) {
  const [selectedTableId, setSelectedTableId] = useState<string>(PREVIEW_TABLES[0].id);
  const [zoneFilter, setZoneFilter] = useState<string>("ALL");
  const [zoom, setZoom] = useState<number>(1);
  const [showDiff, setShowDiff] = useState<boolean>(false);

  const visibleTables = useMemo(() => {
    if (zoneFilter === "ALL") return PREVIEW_TABLES;
    return PREVIEW_TABLES.filter((t) => t.zone === zoneFilter);
  }, [zoneFilter]);

  const selectedTable =
    PREVIEW_TABLES.find((t) => t.id === selectedTableId) ?? PREVIEW_TABLES[0];
  const unassignedGuests = PREVIEW_GUESTS.filter(
    (g) => g.rsvpStatus === "CONFIRMED" && !g.assignedTableId
  );

  if (showSkeletons) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Interactive Seating Planner" subtitle="Inspect tables, drag guests, and lock seats." />
        <PlannerSkeleton />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Interactive Seating Planner"
        subtitle="Top-down venue floorplan with warmth ratings, accessibility slots, seat locks, and plan diffs."
        actions={
          <>
            <Button
              variant={showDiff ? "primary" : "secondary"}
              size="sm"
              icon={<GitCompareArrows className="w-3.5 h-3.5" />}
              onClick={() => setShowDiff((v) => !v)}
            >
              {showDiff ? "Showing Diff vs v2" : "Compare vs Previous Plan"}
            </Button>
          </>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1.5 flex-wrap">
          {["ALL", "Accessible Heated Bay", "Warm Indoor Pavilion", "Stage / VIP Front", "Entrance Draft Zone"].map(
            (zone) => (
              <button
                key={zone}
                type="button"
                onClick={() => setZoneFilter(zone)}
                className={`px-3 py-1 text-xs font-medium rounded-full border transition-colors cursor-pointer ${
                  zoneFilter === zone
                    ? "bg-[var(--color-sage-strong)] text-white border-transparent"
                    : "bg-[var(--color-surface)] text-[var(--color-text-secondary)] border-[var(--color-border)] hover:bg-[var(--color-surface-muted)]"
                }`}
              >
                {zone === "ALL" ? "All Zones" : zone}
              </button>
            )
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <Button
            variant="secondary"
            size="sm"
            aria-label="Zoom out"
            icon={<Minus className="w-3.5 h-3.5" />}
            onClick={() => setZoom((z) => Math.max(0.75, Number((z - 0.1).toFixed(2))))}
          />
          <span className="text-xs font-medium w-12 text-center tabular-nums">
            {Math.round(zoom * 100)}%
          </span>
          <Button
            variant="secondary"
            size="sm"
            aria-label="Zoom in"
            icon={<Plus className="w-3.5 h-3.5" />}
            onClick={() => setZoom((z) => Math.min(1.4, Number((z + 0.1).toFixed(2))))}
          />
          <Button
            variant="ghost"
            size="sm"
            aria-label="Reset zoom"
            icon={<RotateCcw className="w-3.5 h-3.5" />}
            onClick={() => setZoom(1)}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        {/* Top-down Interactive Floorplan Canvas */}
        <Card padded={false} className="lg:col-span-3 overflow-hidden flex flex-col">
          <div className="px-4 py-2.5 border-b border-[var(--color-border)] bg-[var(--color-surface-muted)]/60 flex items-center justify-between text-xs text-[var(--color-text-secondary)]">
            <span>Stage / Mandap Orientation: North (Top)</span>
            <span>Click any circular table to inspect guests &amp; constraints</span>
          </div>

          <div className="relative flex-1 min-h-[460px] overflow-auto bg-[var(--color-canvas)] p-6">
            <div
              className="relative min-w-[680px] min-h-[400px] mx-auto origin-top-left transition-transform duration-200"
              style={{ transform: `scale(${zoom})` }}
            >
              {/* Stage indicator */}
              <div className="mx-auto w-64 py-1.5 mb-6 rounded-full border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-center text-xs font-medium text-[var(--color-text-secondary)]">
                Mandap &amp; Stage (Warm Indoor Zone)
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-6 pt-2">
                {visibleTables.map((table) => {
                  const isSelected = table.id === selectedTable.id;
                  const occupancy = table.assignedGuestIds.length;
                  const isChangedInDiff = showDiff && (table.id === "T-03" || table.id === "T-04");

                  return (
                    <motion.button
                      key={table.id}
                      type="button"
                      onClick={() => setSelectedTableId(table.id)}
                      whileHover={{ scale: 1.02 }}
                      transition={{ duration: 0.16 }}
                      className={`group flex flex-col items-center p-4 rounded-[var(--radius-lg)] border transition-colors cursor-pointer text-center ${
                        isSelected
                          ? "bg-[var(--color-surface)] border-[var(--color-sage-strong)] shadow-[var(--shadow-card)]"
                          : isChangedInDiff
                            ? "bg-[var(--color-warning-bg)] border-[var(--color-warning-border)]"
                            : "bg-[var(--color-surface)] border-[var(--color-border)] hover:border-[var(--color-border-strong)]"
                      }`}
                    >
                      <div
                        className={`w-24 h-24 rounded-full border-2 flex flex-col items-center justify-center transition-colors ${
                          isSelected
                            ? "border-[var(--color-sage-strong)] bg-[var(--color-surface-sage)]"
                            : "border-[var(--color-border-strong)] bg-[var(--color-surface-muted)]"
                        }`}
                      >
                        <span className="text-xs font-semibold text-[var(--color-text-primary)]">
                          {table.id}
                        </span>
                        <span className="text-sm font-bold tabular-nums text-[var(--color-sage-strong)]">
                          {occupancy}/{table.capacity}
                        </span>
                        <span className="text-[10px] text-[var(--color-text-muted)]">seats</span>
                      </div>

                      <p className="mt-2.5 text-sm font-semibold text-[var(--color-text-primary)]">
                        {table.name}
                      </p>
                      <p className="text-[11px] text-[var(--color-text-secondary)]">{table.zone}</p>

                      <div className="mt-2 flex flex-wrap justify-center gap-1">
                        <Badge tone="neutral" icon={<Flame className="w-3 h-3" />}>
                          W{table.warmthRating}
                        </Badge>
                        {table.wheelchairCapacity > 0 ? (
                          <Badge tone="info" icon={<Accessibility className="w-3 h-3" />}>
                            WC {table.wheelchairCapacity}
                          </Badge>
                        ) : null}
                        {table.hasWarning ? (
                          <Badge tone="warning" icon={<TriangleAlert className="w-3 h-3" />}>
                            Draft
                          </Badge>
                        ) : null}
                        {isChangedInDiff ? (
                          <Badge tone="warning">Updated in v3</Badge>
                        ) : null}
                      </div>
                    </motion.button>
                  );
                })}
              </div>
            </div>
          </div>
        </Card>

        {/* Right Inspector & Unassigned Guests */}
        <div className="space-y-4">
          <Card className="space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-xs uppercase tracking-wider text-[var(--color-text-muted)]">
                  Selected Table
                </p>
                <h2 className="font-editorial text-lg font-semibold">{selectedTable.name}</h2>
              </div>
              <Badge tone="sage">
                {selectedTable.assignedGuestIds.length}/{selectedTable.capacity}
              </Badge>
            </div>

            <div className="text-xs text-[var(--color-text-secondary)] space-y-1">
              <p>Zone: {selectedTable.zone}</p>
              <p>
                Warmth: {selectedTable.warmthRating}/5 · Draught: {selectedTable.draughtExposure}
              </p>
              <p>Wheelchair slots: {selectedTable.wheelchairCapacity}</p>
            </div>

            <div className="pt-2 border-t border-[var(--color-border)] space-y-1.5">
              <p className="text-xs font-semibold text-[var(--color-text-primary)] flex items-center gap-1.5">
                <Users className="w-3.5 h-3.5" /> Assigned Sample Seats
              </p>
              {selectedTable.assignedGuestIds.slice(0, 4).map((gid) => {
                const guest = PREVIEW_GUESTS.find((g) => g.id === gid);
                return (
                  <div
                    key={gid}
                    className="flex items-center justify-between px-2.5 py-1.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)] text-xs"
                  >
                    <span className="truncate">{guest ? guest.name : `Guest ${gid}`}</span>
                    {guest?.isLocked ? (
                      <Lock className="w-3 h-3 text-[var(--color-sage-strong)] shrink-0" aria-label="Locked seat" />
                    ) : null}
                  </div>
                );
              })}
            </div>
          </Card>

          <Card className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-editorial text-base font-semibold">Unassigned Drawer</h2>
              <Badge tone="warning">{unassignedGuests.length}</Badge>
            </div>
            <p className="text-xs text-[var(--color-text-secondary)]">
              Drag-and-drop moves validate mandatory rules against the backend in Phase 7.
            </p>
            <div className="space-y-2">
              {unassignedGuests.map((g) => (
                <div
                  key={g.id}
                  className="p-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] space-y-1"
                >
                  <p className="text-xs font-semibold">{g.name}</p>
                  <p className="text-[11px] text-[var(--color-text-secondary)]">{g.familyGroup}</p>
                  {g.requiresWheelchair ? (
                    <Badge tone="info" icon={<Accessibility className="w-3 h-3" />}>
                      Needs Wheelchair
                    </Badge>
                  ) : null}
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
