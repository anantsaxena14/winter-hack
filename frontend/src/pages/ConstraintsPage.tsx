import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Save, ShieldAlert, SlidersHorizontal, Trash2 } from "lucide-react";
import { Badge, Button, Card, Modal, SectionHeader } from "@/components/Primitives";
import { useGuests, useRelationshipMutations, useRelationships } from "@/hooks/useSeatingApi";
import { seatingApi } from "@/services/api";
import type { EventDto, RelationType, SolverWeightsDto } from "@/types/api";

const WEIGHT_LABELS: { key: keyof SolverWeightsDto; label: string; desc: string }[] = [
  { key: "family_cohesion", label: "Family Cohesion", desc: "Keep immediate families consolidated on fewer tables." },
  { key: "elder_warmth", label: "Elderly Warmth", desc: "Favor heated indoor zones away from entrance draughts." },
  { key: "disruption_minimization", label: "Stability / Low Disruption", desc: "Preserve existing table assignments during reoptimization." },
  { key: "vip_preference", label: "VIP & Stage Proximity", desc: "Seat VIP guests near stage or VIP-designated tables." },
  { key: "friend_together", label: "Friend Preferences", desc: "Reward seating requested friends at the same table." },
  { key: "preferred_zone", label: "Preferred Zone", desc: "Match guests' requested venue zone." },
];

export function ConstraintsPage({ event }: { event: EventDto | undefined }) {
  const qc = useQueryClient();
  const eventId = event?.event_id ?? null;
  const { data: guests = [] } = useGuests(eventId);
  const { data: relationships = [] } = useRelationships(eventId);
  const { createRelationship, deleteRelationship } = useRelationshipMutations(eventId);

  const [weights, setWeights] = useState<SolverWeightsDto | null>(event?.weights ?? null);
  const [addOpen, setAddOpen] = useState(false);
  const [guestA, setGuestA] = useState("");
  const [guestB, setGuestB] = useState("");
  const [relType, setRelType] = useState<RelationType>("MUST_SEPARATE");

  useEffect(() => {
    if (event) setWeights(event.weights);
  }, [event]);

  const saveWeightsMut = useMutation({
    mutationFn: () => seatingApi.updateEvent(event!.event_id, event!.event_version, { weights }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["event-summary", eventId] });
      qc.invalidateQueries({ queryKey: ["events"] });
    },
  });

  const guestName = (gid: string) => guests.find((g) => g.guest_id === gid)?.name || gid;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Constraints & Preferences"
        subtitle="Mandatory rules are strictly enforced. Soft preference weights guide optimization and disruption tradeoffs."
        actions={
          <>
            <Button
              variant="secondary"
              icon={<Save className="w-4 h-4" />}
              disabled={!event || !weights}
              loading={saveWeightsMut.isPending}
              loadingText="Saving weights..."
              onClick={() => {
                if (!saveWeightsMut.isPending) saveWeightsMut.mutate();
              }}
            >
              Save Weights
            </Button>
            <Button icon={<Plus className="w-4 h-4" />} onClick={() => setAddOpen(true)} disabled={!event}>
              Add Relationship Rule
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg font-semibold flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-[var(--color-danger-text)]" />
              Guest Relationship Rules ({relationships.length})
            </h2>
            <Badge tone="danger">Mandatory vs. Soft</Badge>
          </div>

          <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-1">
            {relationships.map((r) => (
              <div
                key={r.rel_id}
                className="p-3 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface-muted)]/55 flex items-center justify-between gap-2"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium truncate">
                    {guestName(r.guest_a_id)} ↔ {guestName(r.guest_b_id)}
                  </p>
                  <div className="mt-1 flex items-center gap-1.5">
                    <Badge tone={r.relation_type === "MUST_SEPARATE" ? "danger" : r.relation_type === "MUST_SIT_TOGETHER" ? "sage" : "info"}>
                      {r.relation_type}
                    </Badge>
                    <span className="text-xs text-[var(--color-text-muted)]">
                      {r.is_mandatory ? "Mandatory" : `Weight ${r.weight}`}
                    </span>
                  </div>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete rule ${r.rel_id}`}
                  icon={<Trash2 className="w-3.5 h-3.5" />}
                  onClick={() => deleteRelationship.mutate(r.rel_id)}
                />
              </div>
            ))}
          </div>
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg font-semibold flex items-center gap-2">
              <SlidersHorizontal className="w-4 h-4 text-[var(--color-sage-strong)]" />
              Soft Preference Weights (0–100)
            </h2>
            <Badge tone="sage">Event v{event?.event_version ?? 1}</Badge>
          </div>

          {weights ? (
            <div className="space-y-4">
              {WEIGHT_LABELS.map((item) => (
                <div key={item.key} className="p-3 rounded-[var(--radius-sm)] border border-[var(--color-border)] space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-semibold">{item.label}</span>
                    <span className="text-xs font-semibold tabular-nums text-[var(--color-sage-strong)]">
                      {weights[item.key]}
                    </span>
                  </div>
                  <p className="text-xs text-[var(--color-text-secondary)]">{item.desc}</p>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={weights[item.key]}
                    aria-label={item.label}
                    onChange={(e) =>
                      setWeights((prev) => (prev ? { ...prev, [item.key]: Number(e.target.value) } : prev))
                    }
                    className="w-full accent-[var(--color-sage-strong)] cursor-pointer"
                  />
                </div>
              ))}
            </div>
          ) : null}
        </Card>
      </div>

      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Relationship Constraint">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!guestA || !guestB) return;
            createRelationship.mutate(
              {
                rel_id: `REL-${Date.now().toString(36).toUpperCase()}`,
                guest_a_id: guestA,
                guest_b_id: guestB,
                relation_type: relType,
                is_mandatory: relType !== "PREFER_TOGETHER",
                weight: 70,
              },
              {
                onSuccess: () => {
                  setAddOpen(false);
                },
              }
            );
          }}
        >
          <div className="space-y-1">
            <label htmlFor="rel-a" className="text-xs font-medium">Guest A</label>
            <select id="rel-a" required value={guestA} onChange={(e) => setGuestA(e.target.value)} className="w-full h-9 px-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm">
              <option value="">Select guest...</option>
              {guests.slice(0, 120).map((g) => (
                <option key={g.guest_id} value={g.guest_id}>
                  {g.name} ({g.guest_id})
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="rel-b" className="text-xs font-medium">Guest B</label>
            <select id="rel-b" required value={guestB} onChange={(e) => setGuestB(e.target.value)} className="w-full h-9 px-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm">
              <option value="">Select guest...</option>
              {guests.slice(0, 120).map((g) => (
                <option key={g.guest_id} value={g.guest_id}>
                  {g.name} ({g.guest_id})
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="rel-type" className="text-xs font-medium">Rule Type</label>
            <select id="rel-type" value={relType} onChange={(e) => setRelType(e.target.value as RelationType)} className="w-full h-9 px-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm">
              <option value="MUST_SEPARATE">MUST_SEPARATE (Mandatory)</option>
              <option value="MUST_SIT_TOGETHER">MUST_SIT_TOGETHER (Mandatory)</option>
              <option value="PREFER_TOGETHER">PREFER_TOGETHER (Soft Preference)</option>
            </select>
          </div>
          {createRelationship.error ? (
            <p className="text-xs text-[var(--color-danger-text)]">{createRelationship.error.message}</p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button type="submit" loading={createRelationship.isPending} loadingText="Saving rule...">
              Save Rule
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
