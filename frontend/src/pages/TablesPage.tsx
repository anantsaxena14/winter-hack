import { TableIcon } from "@/components/TableIcon";
import { useState } from "react";
import { Accessibility, Crown, Flame, Plus, Trash2, Wind } from "lucide-react";
import { Badge, Button, Card, Modal, SectionHeader } from "@/components/Primitives";
import { TableListSkeleton } from "@/components/Skeletons";
import { useTableMutations, useTables } from "@/hooks/useSeatingApi";
import type { SeatingPlanDto, TableDto } from "@/types/api";


function nextTableId(existingTables: TableDto[]): string {
  const used = new Set(existingTables.map((t) => t.table_id));
  let maxNum = 0;
  for (const t of existingTables) {
    const m = /^T-(\d+)$/.exec(t.table_id);
    if (m) maxNum = Math.max(maxNum, Number(m[1]));
  }
  let candidateNum = Math.max(existingTables.length + 1, maxNum + 1);
  while (used.has(`T-${String(candidateNum).padStart(2, "0")}`)) {
    candidateNum += 1;
  }
  return `T-${String(candidateNum).padStart(2, "0")}`;
}

export function TablesPage({
  eventId,
  zones,
  activePlan,
}: {
  eventId: string | null;
  zones: string[];
  activePlan: SeatingPlanDto | null;
}) {
  const { data: tables = [], isLoading } = useTables(eventId);
  const { createTable, patchTable, deleteTable } = useTableMutations(eventId);

  const [addOpen, setAddOpen] = useState(false);
  const [name, setName] = useState("");
  const [zone, setZone] = useState(zones[0] || "Warm Indoor Pavilion");
  const [capacity, setCapacity] = useState("");
  const [wcCapacity, setWcCapacity] = useState("");
  const [warmth, setWarmth] = useState("");
  const [isVipOnly, setIsVipOnly] = useState(false);


  const occByTable: Record<string, number> = {};
  if (activePlan) {
    Object.values(activePlan.assignments).forEach((tid) => {
      occByTable[tid] = (occByTable[tid] || 0) + 1;
    });
  }

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || createTable.isPending) return;
    createTable.mutate(
      {
        table_id: nextTableId(tables),
        name: name.trim(),
        capacity: Math.max(1, Number(capacity || 10)),
        wheelchair_capacity: Math.max(0, Number(wcCapacity || 1)),
        zone,
        warmth_rating: Math.min(5, Math.max(1, Number(warmth || 4))),
        is_vip_only: isVipOnly,
      },
      {
        onSuccess: () => {
          setAddOpen(false);
          setName("");
          setCapacity("");
          setWcCapacity("");
          setWarmth("");
          setIsVipOnly(false);
        },
      }
    );
  };

  if (!eventId) {
    return (
      <Card className="text-sm text-[var(--color-text-secondary)]">
        Create or select a wedding event first to configure tables and seating zones.
      </Card>
    );
  }

  if (isLoading) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Tables & Venue Zones" subtitle="Configure capacities, warmth, and accessibility." />
        <TableListSkeleton rows={6} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title={`Tables & Venue Zones (${tables.length})`}
        subtitle="Configure capacities, wheelchair slots, warmth ratings, availability, and VIP designation."
        actions={
          <Button icon={<Plus className="w-4 h-4" />} onClick={() => setAddOpen(true)}>
            Add Table
          </Button>
        }
      />

      <div className="flex flex-wrap gap-2">
        {zones.map((z) => (
          <Badge key={z} tone="neutral">
            {z}
          </Badge>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {tables.map((t: TableDto) => {
          const occ = occByTable[t.table_id] || 0;
          return (
            <Card key={t.table_id} className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <TableIcon table={t} occupied={occ} />
                <div className="min-w-0 flex-1 break-words">
                  <h2 className="font-semibold text-[var(--color-text-primary)]">{t.name}</h2>
                  <p className="text-xs text-[var(--color-text-secondary)]">
                    {t.table_id} · {t.zone}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    patchTable.mutate({
                      tableId: t.table_id,
                      patch: { is_available: !t.is_available },
                    })
                  }
                  className="cursor-pointer"
                >
                  <Badge tone={t.is_available ? "success" : "danger"}>
                    {t.is_available ? "Available" : "Unavailable"}
                  </Badge>
                </button>
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                  <p className="text-[var(--color-text-muted)]">Occupancy</p>
                  <p className="mt-0.5 font-semibold text-sm tabular-nums">
                    {occ} / {t.capacity} seats
                  </p>
                </div>
                <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]">
                  <p className="text-[var(--color-text-muted)]">Warmth Rating</p>
                  <p className="mt-0.5 font-semibold text-sm flex items-center gap-1">
                    <Flame className="w-3.5 h-3.5 text-[var(--color-warning-text)]" />
                    {t.warmth_rating} / 5
                  </p>
                </div>
              </div>

              <div className="flex items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1.5">
                  <Badge tone="info" icon={<Accessibility className="w-3 h-3" />}>
                    {t.wheelchair_capacity} WC
                  </Badge>
                  <Badge tone={t.draught_exposure === "HIGH" ? "warning" : "neutral"} icon={<Wind className="w-3 h-3" />}>
                    {t.draught_exposure}
                  </Badge>
                  {t.is_vip_only ? (
                    <Badge tone="sage" icon={<Crown className="w-3 h-3" />}>
                      VIP
                    </Badge>
                  ) : null}
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete ${t.name}`}
                  icon={<Trash2 className="w-3.5 h-3.5" />}
                  onClick={() => deleteTable.mutate(t.table_id)}
                />
              </div>
            </Card>
          );
        })}
      </div>

      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Venue Table">
        <form className="space-y-4" onSubmit={handleCreate}>
          <div className="space-y-1">
            <label htmlFor="t-name" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Table Name
            </label>
            <input
              id="t-name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Lotus Heated Table"
              className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="t-zone" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Venue Zone
            </label>
            <select
              id="t-zone"
              value={zone}
              onChange={(e) => setZone(e.target.value)}
              className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
            >
              {zones.map((z) => (
                <option key={z} value={z}>
                  {z}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="space-y-1">
              <label htmlFor="t-cap" className="text-xs font-medium">Capacity</label>
              <input id="t-cap" type="number" min={1} max={50} placeholder="10" value={capacity} onChange={(e) => setCapacity(e.target.value)} className="w-full h-9 px-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm" />
            </div>
            <div className="space-y-1">
              <label htmlFor="t-wc" className="text-xs font-medium">WC Slots</label>
              <input id="t-wc" type="number" min={0} max={50} placeholder="1" value={wcCapacity} onChange={(e) => setWcCapacity(e.target.value)} className="w-full h-9 px-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm" />
            </div>
            <div className="space-y-1">
              <label htmlFor="t-warm" className="text-xs font-medium">Warmth (1–5)</label>
              <input id="t-warm" type="number" min={1} max={5} placeholder="4" value={warmth} onChange={(e) => setWarmth(e.target.value)} className="w-full h-9 px-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm" />
            </div>
          </div>
          <p className="text-xs text-[var(--color-text-muted)]">This table will take slot {tables.length + 1}. Drag tables in the planner to reorder them.</p>
          <label className="flex items-center gap-2 text-xs cursor-pointer">
            <input type="checkbox" checked={isVipOnly} onChange={(e) => setIsVipOnly(e.target.checked)} />
            VIP-Only Table
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button type="submit" loading={createTable.isPending} loadingText="Saving table...">
              Save Table
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
