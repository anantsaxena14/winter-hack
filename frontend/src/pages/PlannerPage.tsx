import { memo, useMemo, useState } from "react";
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  pointerWithin,
  rectIntersection,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Accessibility,
  AlertCircle,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  CheckCircle2,
  Crown,
  Flame,
  GitCompareArrows,
  GripVertical,
  HeartHandshake,
  LayoutGrid,
  Lock,
  Minus,
  Plus,
  RotateCcw,
  TriangleAlert,
  Unlock,
  Users,
} from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { PlannerSkeleton } from "@/components/Skeletons";
import { useGuestMutations, useGuests, usePlans, useTables } from "@/hooks/useSeatingApi";
import { seatingApi } from "@/services/api";
import type { GuestDto, SeatingPlanDto, TableDto } from "@/types/api";

function DraggableGuestChip({
  guest,
  onToggleLock,
}: {
  guest: GuestDto;
  onToggleLock?: () => void;
}) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: guest.guest_id,
    data: { guest },
  });

  return (
    <div
      ref={setNodeRef}
      className={`flex items-center justify-between gap-2 p-2 rounded-[var(--radius-sm)] border bg-[var(--color-surface)] text-xs transition-opacity ${
        isDragging ? "opacity-40 border-[var(--color-sage-strong)]" : "border-[var(--color-border)]"
      }`}
    >
      <div className="flex items-center gap-1.5 min-w-0">
        <button
          type="button"
          {...listeners}
          {...attributes}
          aria-label={`Drag ${guest.name}`}
          className="p-0.5 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] cursor-grab active:cursor-grabbing"
        >
          <GripVertical className="w-3.5 h-3.5" />
        </button>
        <div className="min-w-0">
          <p className="font-medium truncate">{guest.name}</p>
          <div className="flex items-center gap-1 flex-wrap text-[10px] text-[var(--color-text-muted)]">
            <span>{guest.family_id || guest.guest_id}</span>
            {guest.requires_wheelchair ? (
              <Accessibility className="w-3 h-3 text-[var(--color-info-text)]" aria-label="Wheelchair" />
            ) : null}
            {guest.is_elderly ? (
              <HeartHandshake className="w-3 h-3 text-[var(--color-warning-text)]" aria-label="Elderly" />
            ) : null}
            {guest.is_vip ? (
              <Crown className="w-3 h-3 text-[var(--color-sage-strong)]" aria-label="VIP" />
            ) : null}
          </div>
        </div>
      </div>

      {onToggleLock ? (
        <button
          type="button"
          onClick={onToggleLock}
          aria-label={guest.is_locked ? `Unlock ${guest.name}` : `Lock ${guest.name}`}
          className="p-1 rounded hover:bg-[var(--color-surface-muted)] cursor-pointer shrink-0"
        >
          {guest.is_locked ? (
            <Lock className="w-3.5 h-3.5 text-[var(--color-sage-strong)]" />
          ) : (
            <Unlock className="w-3.5 h-3.5 text-[var(--color-text-muted)]" />
          )}
        </button>
      ) : null}
    </div>
  );
}

const DroppableTableCircle = memo(function DroppableTableCircle({
  table,
  occupants,
  isSelected,
  isChanged,
  onSelect,
  saving,
}: {
  table: TableDto;
  occupants: GuestDto[];
  isSelected: boolean;
  isChanged: boolean;
  onSelect: (id: string) => void;
  saving: boolean;
}) {
  const { isOver, setNodeRef } = useDroppable({
    id: table.table_id,
    data: { table },
  });

  const drag = useDraggable({
    id: `table:${table.table_id}`,
    data: { dragTable: table },
    disabled: saving,
  });

  const wcUsed = occupants.filter((g) => g.requires_wheelchair).length;
  const hasLocked = occupants.some((g) => g.is_locked);
  const full = occupants.length >= table.capacity;

  return (
    <button
      ref={(node) => { setNodeRef(node); drag.setNodeRef(node); }}
      onPointerDown={event => drag.listeners?.onPointerDown(event)}
      aria-label={`Select or move ${table.name}, ${occupants.length} of ${table.capacity} seats`}
      type="button"
      onClick={() => onSelect(table.table_id)}
      className={`relative w-32 h-[132px] flex flex-col items-center p-2.5 rounded-[var(--radius-lg)] border transition-colors duration-150 cursor-grab active:cursor-grabbing text-center ${drag.isDragging ? "opacity-40" : ""} ${
        isOver
          ? "bg-[var(--color-surface-sage)] border-[var(--color-sage-strong)] ring-2 ring-[var(--color-sage)] scale-105 z-20"
          : isSelected
            ? "bg-[var(--color-surface)] border-[var(--color-sage-strong)] shadow-[var(--shadow-card)] z-10"
            : isChanged
              ? "bg-[var(--color-warning-bg)] border-[var(--color-warning-border)]"
              : "bg-[var(--color-surface)] border-[var(--color-border)] hover:border-[var(--color-border-strong)]"
      }`}
    >
      <span className="absolute left-0 top-0 p-2 touch-none text-[var(--color-text-muted)]" title="Drag to reorder">
        <GripVertical className="h-4 w-4" />
      </span>
      <div
        className={`w-16 h-16 rounded-full border-2 flex flex-col items-center justify-center ${
          !table.is_available
            ? "border-[var(--color-danger-border)] bg-[var(--color-danger-bg)]"
            : isSelected || isOver
              ? "border-[var(--color-sage-strong)] bg-[var(--color-surface-sage)]"
              : full
                ? "border-[var(--color-sage)] bg-[var(--color-surface-muted)]"
                : "border-[var(--color-border-strong)] bg-[var(--color-canvas)]"
        }`}
      >
        <span title={table.table_id} className="max-w-[54px] truncate text-[10px] font-semibold text-[var(--color-text-muted)]">{table.table_id}</span>
        <span className="text-xs font-bold tabular-nums text-[var(--color-text-primary)]">
          {occupants.length}/{table.capacity}
        </span>
      </div>
      <p className="mt-1.5 text-[11px] font-semibold truncate w-full">{table.name}</p>
      <div className="mt-1 flex flex-wrap justify-center gap-1 text-[10px]">
        <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-[var(--color-surface-muted)]">
          <Flame className="w-2.5 h-2.5 text-[var(--color-warning-text)]" />
          {table.warmth_rating}
        </span>
        {table.wheelchair_capacity > 0 ? (
          <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-[var(--color-info-bg)] text-[var(--color-info-text)]">
            <Accessibility className="w-2.5 h-2.5" />
            {wcUsed}/{table.wheelchair_capacity}
          </span>
        ) : null}
        {hasLocked ? (
          <span className="inline-flex items-center px-1 py-0.5 rounded bg-[var(--color-surface-sage)] text-[var(--color-sage-strong)]">
            <Lock className="w-2.5 h-2.5" />
          </span>
        ) : null}
        {table.draught_exposure === "HIGH" ? (
          <span className="inline-flex items-center px-1 py-0.5 rounded bg-[var(--color-warning-bg)] text-[var(--color-warning-text)]">
            <TriangleAlert className="w-2.5 h-2.5" />
          </span>
        ) : null}
      </div>
    </button>
  );
});

export function PlannerPage({
  eventId,
  zones,
  activePlan,
}: {
  eventId: string | null;
  zones: string[];
  activePlan: SeatingPlanDto | null;
}) {
  const qc = useQueryClient();
  const { data: guests = [], isLoading: loadingGuests } = useGuests(eventId);
  const { data: tables = [], isLoading: loadingTables } = useTables(eventId);
  const { data: plans = [] } = usePlans(eventId);
  const { patchGuest } = useGuestMutations(eventId);
  const [dragTable, setDragTable] = useState<TableDto | null>(null);

  const [selectedTableId, setSelectedTableId] = useState<string | null>(null);
  const [zoneFilter, setZoneFilter] = useState<string>("ALL");
  const [guestFilter, setGuestFilter] = useState<"ALL" | "WHEELCHAIR" | "ELDERLY" | "VIP" | "LOCKED">("ALL");
  const [zoom, setZoom] = useState<number>(0.9);
  const [showDiff, setShowDiff] = useState<boolean>(false);
  const [activeDragGuest, setActiveDragGuest] = useState<GuestDto | null>(null);
  const [moveFeedback, setMoveFeedback] = useState<{ type: "error" | "success"; text: string } | null>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor)
  );

  const validTableIds = useMemo(() => new Set(tables.map((t) => t.table_id)), [tables]);

  const assignmentsMap = useMemo(() => {
    const clean: Record<string, string> = {};
    if (activePlan) {
      Object.entries(activePlan.assignments).forEach(([gid, tid]) => {
        if (loadingTables || validTableIds.has(tid)) {
          clean[gid] = tid;
        }
      });
      return clean;
    }
    guests.forEach((g) => {
      if (
        g.rsvp_status === "CONFIRMED" &&
        g.assigned_table_id &&
        (loadingTables || validTableIds.has(g.assigned_table_id))
      ) {
        clean[g.guest_id] = g.assigned_table_id;
      }
    });
    return clean;
  }, [activePlan, guests, loadingTables, validTableIds]);

  const previousPlan = plans.length > 1 ? plans[1] : null;

  const moveMut = useMutation({
    mutationFn: async ({ guestId, targetTableId }: { guestId: string; targetTableId: string }) => {
      const check = await seatingApi.validateMove(eventId!, guestId, targetTableId);
      if (!check.valid) {
        throw new Error(check.violations.join(" "));
      }
      return seatingApi.executeMove(eventId!, guestId, targetTableId);
    },
    onSuccess: (updatedPlan) => {
      setMoveFeedback({
        type: "success",
        text: `Move validated & saved as Plan v${updatedPlan.plan_version} (0 mandatory violations).`,
      });
      qc.invalidateQueries({ queryKey: ["event-summary", eventId] });
      qc.invalidateQueries({ queryKey: ["guests", eventId] });
      qc.invalidateQueries({ queryKey: ["plans", eventId] });
    },
    onError: (err: Error) => {
      setMoveFeedback({ type: "error", text: err.message });
    },
  });

  const arrangeMut = useMutation({
    mutationFn: async (ordered: TableDto[]) => {
      if (!eventId) return 0;
      const result = await seatingApi.arrangeTables(eventId, ordered.map(t => t.table_id));
      return result.moved;
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["tables", eventId] });
      qc.invalidateQueries({ queryKey: ["event-summary", eventId] });
      qc.invalidateQueries({ queryKey: ["events"] });
    },
    onSuccess: (moved, ordered) => {
      qc.setQueryData(["tables", eventId], ordered.map((t, grid_order) => ({
        ...t, grid_order, x: 100 + (grid_order % 7) * 140, y: 125 + Math.floor(grid_order / 7) * 145,
      })));
      setMoveFeedback({
        type: "success",
        text:
          moved > 0
            ? `Arranged ${moved} table(s) neatly onto the 7-column venue grid.`
            : "All tables are already cleanly aligned on the venue grid.",
      });
    },
    onError: (err: Error) => {
      setMoveFeedback({ type: "error", text: err.message });
    },
  });

  const visibleTables = useMemo(() => {
    if (zoneFilter === "ALL") return tables;
    return tables.filter((t) => t.zone === zoneFilter);
  }, [tables, zoneFilter]);

  const selectedTable =
    visibleTables.find((t) => t.table_id === selectedTableId) ?? visibleTables[0];

  const selectedIndex = selectedTable ? visibleTables.indexOf(selectedTable) : -1;

  function reorder(from: number, to: number) {
    if (arrangeMut.isPending || from < 0 || to < 0 || to >= visibleTables.length || from === to) return;
    const ordered = [...visibleTables];
    const [moved] = ordered.splice(from, 1);
    ordered.splice(to, 0, moved);
    setSelectedTableId(moved.table_id);
    // Filtered-out tables keep their slots in the full venue.
    let index = 0;
    arrangeMut.mutate(tables.map(t => zoneFilter === "ALL" || t.zone === zoneFilter ? ordered[index++] : t));
  }

  const occupantsByTable = useMemo(() => {
    const map: Record<string, GuestDto[]> = {};
    guests.forEach((g) => {
      if (g.rsvp_status !== "CONFIRMED") return;
      const tid = assignmentsMap[g.guest_id];
      if (tid) {
        if (!map[tid]) map[tid] = [];
        map[tid].push(g);
      }
    });
    return map;
  }, [guests, assignmentsMap]);

  const unassignedGuests = useMemo(() => {
    return guests.filter((g) => {
      if (g.rsvp_status !== "CONFIRMED" || assignmentsMap[g.guest_id]) return false;
      if (guestFilter === "WHEELCHAIR") return g.requires_wheelchair;
      if (guestFilter === "ELDERLY") return g.is_elderly;
      if (guestFilter === "VIP") return g.is_vip;
      if (guestFilter === "LOCKED") return g.is_locked;
      return true;
    });
  }, [guests, assignmentsMap, guestFilter]);

  const selectedOccupants = useMemo(() => {
    if (!selectedTable) return [];
    const list = occupantsByTable[selectedTable.table_id] || [];
    return list.filter((g) => {
      if (guestFilter === "WHEELCHAIR") return g.requires_wheelchair;
      if (guestFilter === "ELDERLY") return g.is_elderly;
      if (guestFilter === "VIP") return g.is_vip;
      if (guestFilter === "LOCKED") return g.is_locked;
      return true;
    });
  }, [selectedTable, occupantsByTable, guestFilter]);

  const handleDragStart = (evt: DragStartEvent) => {
    setDragTable(evt.active.data.current?.dragTable ?? null);
    const guest = evt.active.data.current?.guest as GuestDto | undefined;
    setActiveDragGuest(guest ?? null);
  };

  const handleDragEnd = (evt: DragEndEvent) => {
    setActiveDragGuest(null);
    const guest = evt.active.data.current?.guest as GuestDto | undefined;
    const targetTable = evt.over?.data.current?.table as TableDto | undefined;
    setDragTable(null);
    const source = evt.active.data.current?.dragTable as TableDto | undefined;
    if (source && targetTable) {
      reorder(visibleTables.findIndex(t => t.table_id === source.table_id),
              visibleTables.findIndex(t => t.table_id === targetTable.table_id));
      return;
    }
    if (!guest || !targetTable || !eventId) return;
    if (assignmentsMap[guest.guest_id] === targetTable.table_id) return;
    moveMut.mutate({ guestId: guest.guest_id, targetTableId: targetTable.table_id });
  };

  if (!eventId) {
    return (
      <Card className="text-sm text-[var(--color-text-secondary)]">
        Create or select a wedding event first to open the interactive seating planner.
      </Card>
    );
  }

  if (loadingGuests || loadingTables) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Interactive Seating Planner" subtitle="Loading venue floorplan and guests..." />
        <PlannerSkeleton />
      </div>
    );
  }

  return (
    <DndContext sensors={sensors} collisionDetection={args => args.pointerCoordinates ? pointerWithin(args) : rectIntersection(args)}
      onDragCancel={() => { setDragTable(null); setActiveDragGuest(null); }} onDragStart={handleDragStart} onDragEnd={handleDragEnd}>
      <div className="space-y-4">
        <SectionHeader
          title="Interactive Seating Planner"
          subtitle="Drag any guest chip onto a table to validate & move live against hard constraints, or click a table to inspect and lock seats."
          actions={
            <Button
              variant={showDiff ? "primary" : "secondary"}
              size="sm"
              icon={<GitCompareArrows className="w-3.5 h-3.5" />}
              disabled={!previousPlan}
              onClick={() => setShowDiff((v) => !v)}
            >
              {showDiff && previousPlan
                ? `Diff vs Plan v${previousPlan.plan_version}`
                : "Compare Previous Plan"}
            </Button>
          }
        />

        {moveFeedback ? (
          <div
            role="alert"
            className={`p-3 rounded-[var(--radius-md)] border flex items-start gap-2 text-xs ${
              moveFeedback.type === "error"
                ? "bg-[var(--color-danger-bg)] border-[var(--color-danger-border)] text-[var(--color-danger-text)]"
                : "bg-[var(--color-success-bg)] border-[var(--color-success-border)] text-[var(--color-success-text)]"
            }`}
          >
            {moveFeedback.type === "error" ? (
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            ) : (
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            )}
            <span>{moveFeedback.text}</span>
            <button type="button" className="ml-auto underline" onClick={() => setMoveFeedback(null)}>Dismiss</button>
          </div>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 flex-wrap">
            <select
              aria-label="Filter tables by zone"
              value={zoneFilter}
              onChange={(e) => setZoneFilter(e.target.value)}
              className="h-8 px-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-xs font-medium"
            >
              <option value="ALL">All Zones ({tables.length} tables)</option>
              {zones.map((z) => (
                <option key={z} value={z}>
                  {z}
                </option>
              ))}
            </select>

            {(["ALL", "WHEELCHAIR", "ELDERLY", "VIP", "LOCKED"] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setGuestFilter(f)}
                className={`px-2.5 py-1 text-xs font-medium rounded-full border cursor-pointer ${
                  guestFilter === f
                    ? "bg-[var(--color-sage-strong)] text-white border-transparent"
                    : "bg-[var(--color-surface)] text-[var(--color-text-secondary)] border-[var(--color-border)]"
                }`}
              >
                {f === "ALL" ? "All Guests" : f}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1 flex-wrap">
            <Button
              variant="secondary"
              size="sm"
              icon={<LayoutGrid className="w-3.5 h-3.5" />}
              loading={arrangeMut.isPending}
              loadingText="Arranging..."
              disabled={tables.length === 0}
              onClick={() => arrangeMut.mutate([...tables].sort((a, b) => (a.creation_order ?? 0) - (b.creation_order ?? 0)))}
            >
              Reset to creation order
            </Button>
            <Button
              variant="secondary"
              size="sm"
              aria-label="Zoom out"
              icon={<Minus className="w-3.5 h-3.5" />}
              onClick={() => setZoom((z) => Math.max(0.55, Number((z - 0.1).toFixed(2))))}
            />
            <span className="text-xs font-medium w-11 text-center tabular-nums">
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
              onClick={() => setZoom(0.9)}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
          <Card padded={false} className="lg:col-span-3 overflow-hidden flex flex-col">
            <div className="px-4 py-2 border-b border-[var(--color-border)] bg-[var(--color-surface-muted)]/60 flex items-center justify-between text-xs text-[var(--color-text-secondary)]">
              <span>Stage / Mandap (North) · Scroll or pan to view all tables</span>
              <span>Drag a table to reorder or drop a guest to move them</span>
            </div>

            <div className="relative flex-1 h-[560px] overflow-auto bg-[var(--color-canvas)] p-6">
              <div className="mx-auto w-max" style={{ zoom }}>
                <div className="mx-auto w-72 py-1.5 rounded-full border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-center text-xs font-medium text-[var(--color-text-secondary)]">
                  Mandap &amp; Stage (Warm Indoor Zone)
                </div>

                <div className="mt-4 grid grid-cols-7 gap-x-3 gap-y-[13px]">
                  {visibleTables.map((t) => {
                    const occ = occupantsByTable[t.table_id] || [];
                    const isChanged =
                      showDiff &&
                      previousPlan !== null &&
                      occ.some((g) => previousPlan.assignments[g.guest_id] !== t.table_id);

                    return (
                      <DroppableTableCircle
                        key={t.table_id}
                        table={t}
                        saving={arrangeMut.isPending}
                        occupants={occ}
                        isSelected={selectedTable?.table_id === t.table_id}
                        isChanged={isChanged}
                        onSelect={setSelectedTableId}
                      />
                    );
                  })}
                </div>
              </div>
            </div>
          </Card>

          <div className="space-y-4">
            {selectedTable ? (
              <Card className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-[var(--color-text-muted)]">
                      Selected Table
                    </p>
                    <h2 className="font-editorial text-lg font-semibold">{selectedTable.name}</h2>
                  </div>
                  <Badge tone="sage">
                    {(occupantsByTable[selectedTable.table_id] || []).length}/{selectedTable.capacity}
                  </Badge>
                </div>

                <div className="text-xs text-[var(--color-text-secondary)] space-y-1">
                  <p>{selectedTable.zone}</p>
                  <p>
                    Warmth {selectedTable.warmth_rating}/5 · WC slots: {selectedTable.wheelchair_capacity} · Draught:{" "}
                    {selectedTable.draught_exposure}
                  </p>
                </div>

                {/* Reposition Table Controls */}
                <div className="flex items-center justify-between pt-1 border-t border-[var(--color-border)] text-xs">
                  <span className="text-[var(--color-text-muted)]">Slot {selectedIndex + 1} of {visibleTables.length}</span>
                  <div className="flex items-center gap-0.5">
                    <Button variant="ghost" size="sm" aria-label="Move table left" icon={<ArrowLeft className="w-3 h-3" />} disabled={arrangeMut.isPending || selectedIndex % 7 === 0} onClick={() => reorder(selectedIndex, selectedIndex - 1)} />
                    <Button variant="ghost" size="sm" aria-label="Move table up" icon={<ArrowUp className="w-3 h-3" />} disabled={arrangeMut.isPending || selectedIndex < 7} onClick={() => reorder(selectedIndex, selectedIndex - 7)} />
                    <Button variant="ghost" size="sm" aria-label="Move table down" icon={<ArrowDown className="w-3 h-3" />} disabled={arrangeMut.isPending || selectedIndex + 7 >= visibleTables.length} onClick={() => reorder(selectedIndex, selectedIndex + 7)} />
                    <Button variant="ghost" size="sm" aria-label="Move table right" icon={<ArrowRight className="w-3 h-3" />} disabled={arrangeMut.isPending || selectedIndex % 7 === 6 || selectedIndex + 1 >= visibleTables.length} onClick={() => reorder(selectedIndex, selectedIndex + 1)} />
                  </div>
                </div>

                <div className="pt-2 border-t border-[var(--color-border)] space-y-1.5 max-h-60 overflow-y-auto pr-1">
                  <p className="text-xs font-semibold flex items-center gap-1.5">
                    <Users className="w-3.5 h-3.5" /> Seated Guests ({selectedOccupants.length})
                  </p>
                  {selectedOccupants.length === 0 ? (
                    <p className="text-xs text-[var(--color-text-muted)]">No guests seated here matching filter.</p>
                  ) : (
                    selectedOccupants.map((g) => (
                      <DraggableGuestChip
                        key={g.guest_id}
                        guest={g}
                        onToggleLock={() =>
                          patchGuest.mutate({
                            guestId: g.guest_id,
                            patch: { assigned_table_id: selectedTable.table_id, is_locked: !g.is_locked },
                          })
                        }
                      />
                    ))
                  )}
                </div>
              </Card>
            ) : null}

            <Card className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-editorial text-base font-semibold">Unassigned Guests</h2>
                <Badge tone={unassignedGuests.length > 0 ? "warning" : "success"}>
                  {unassignedGuests.length}
                </Badge>
              </div>
              <div className="space-y-1.5 max-h-52 overflow-y-auto pr-1">
                {unassignedGuests.length === 0 ? (
                  <p className="text-xs text-[var(--color-text-secondary)]">
                    All confirmed guests are seated.
                  </p>
                ) : (
                  unassignedGuests.slice(0, 40).map((g) => <DraggableGuestChip key={g.guest_id} guest={g} />)
                )}
              </div>
            </Card>
          </div>
        </div>
      </div>

      <DragOverlay dropAnimation={dragTable ? null : undefined}>
        {dragTable && (
          <div className="rounded-xl border border-[var(--color-sage-strong)] bg-[var(--color-surface)] p-2 text-center text-xs shadow-lg">
            <GripVertical className="mx-auto h-4 w-4" />
            {dragTable.name}
          </div>
        )}
        {activeDragGuest ? (
          <div className="px-3 py-1.5 rounded-[var(--radius-sm)] bg-[var(--color-surface)] border border-[var(--color-sage-strong)] shadow-[var(--shadow-card)] text-xs font-semibold">
            {activeDragGuest.name}
          </div>
        ) : null}
      </DragOverlay>
    </DndContext>
  );
}
