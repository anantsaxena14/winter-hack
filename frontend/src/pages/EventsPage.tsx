import { Rosette } from "@/components/art";
import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Calendar, CheckCircle2, MapPin, Plus, Trash2, TriangleAlert, Users } from "lucide-react";
import { Badge, Button, Card, Modal, SectionHeader } from "@/components/Primitives";
import { seatingApi } from "@/services/api";
import type { EventDto, EventSummaryDto } from "@/types/api";

interface EventsPageProps {
  events: EventDto[];
  activeEventId: string | null;
  activeSummary?: EventSummaryDto;
  onSelectEvent: (id: string) => void;
  openCreateRequested?: boolean;
  onConsumeCreateRequest?: () => void;
}

export function EventsPage({
  events,
  activeEventId,
  activeSummary,
  onSelectEvent,
  openCreateRequested = false,
  onConsumeCreateRequest,
}: EventsPageProps) {
  const qc = useQueryClient();
  const [modalOpen, setModalOpen] = useState(openCreateRequested);
  const [deleteTarget, setDeleteTarget] = useState<EventDto | null>(null);
  const [planActionNotice, setPlanActionNotice] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [eventDate, setEventDate] = useState("");
  const [venue, setVenue] = useState("");
  const [capacity, setCapacity] = useState("");

  useEffect(() => {
    if (openCreateRequested) {
      setModalOpen(true);
      onConsumeCreateRequest?.();
    }
  }, [openCreateRequested, onConsumeCreateRequest]);

  const createMut = useMutation({
    mutationFn: () =>
      seatingApi.createEvent({
        name: name.trim(),
        event_date: eventDate || "2026-12-22",
        venue: venue.trim() || "Wedding Venue",
        target_capacity: Math.max(1, Number(capacity || 400)),
      }),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["events"] });
      setModalOpen(false);
      setName("");
      setEventDate("");
      setVenue("");
      setCapacity("");
      onSelectEvent(created.event_id);
    },
  });

  const deletePlanMut = useMutation({
    mutationFn: (targetEventId: string) => seatingApi.deleteLatestPlan(targetEventId),
    onSuccess: (res, targetEventId) => {
      setDeleteTarget(null);
      setPlanActionNotice(
        `Archived seating plan v${res.archived_plan_version}. Active plan reference cleared and Generate Seating Plan restored (guests, venue, constraints, and audit/invitation records preserved).`
      );
      qc.invalidateQueries({ queryKey: ["events"] });
      qc.invalidateQueries({ queryKey: ["event-summary", targetEventId] });
      qc.invalidateQueries({ queryKey: ["plans", targetEventId] });
      qc.invalidateQueries({ queryKey: ["guests", targetEventId] });
    },
  });

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Wedding Events"
        subtitle="Each event maintains isolated guests, tables, constraints, and versioned seating plans."
        actions={
          <Button icon={<Plus className="w-4 h-4" />} onClick={() => setModalOpen(true)}>
            New Event
          </Button>
        }
      />

      {planActionNotice ? (
        <Card className="bg-[var(--color-success-bg)] border-[var(--color-success-border)] text-xs text-[var(--color-success-text)]">
          {planActionNotice}
        </Card>
      ) : null}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {events.map((ev) => {
          const isCurrent = ev.event_id === activeEventId;
          const latestVersion =
            isCurrent && activeSummary?.latest_plan_version !== undefined
              ? activeSummary.latest_plan_version
              : ev.accepted_plan_version;
          const hasPlanToDelete = latestVersion !== null || ev.accepted_plan_version !== null;
          return (
            <Card
              key={ev.event_id}
              className={`relative overflow-hidden space-y-4 transition-colors ${
                isCurrent ? "border-[var(--color-sage)] bg-[var(--color-surface)]" : ""
              }`}
            >
              <Rosette className="pointer-events-none absolute -top-12 -right-12 size-44 text-gold/25" />
              <div className="relative flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-editorial text-xl font-semibold">{ev.name}</h2>
                  <p className="mt-1 text-xs text-[var(--color-text-secondary)] flex items-center gap-1.5">
                    <MapPin className="w-3.5 h-3.5" />
                    <span>{ev.venue}</span>
                  </p>
                </div>
                {isCurrent ? (
                  <Badge tone="success" icon={<CheckCircle2 className="w-3.5 h-3.5" />}>
                    Active
                  </Badge>
                ) : (
                  <Badge tone="neutral">v{ev.event_version}</Badge>
                )}
              </div>

              <div className="grid grid-cols-3 gap-2 pt-2 border-t border-[var(--color-border)] text-xs">
                <div>
                  <p className="text-[var(--color-text-muted)]">Date</p>
                  <p className="mt-0.5 font-medium flex items-center gap-1">
                    <Calendar className="w-3.5 h-3.5 text-[var(--color-sage)]" />
                    {ev.event_date}
                  </p>
                </div>
                <div>
                  <p className="text-[var(--color-text-muted)]">Capacity</p>
                  <p className="mt-0.5 font-medium flex items-center gap-1">
                    <Users className="w-3.5 h-3.5 text-[var(--color-sage)]" />
                    {ev.target_capacity} seats
                  </p>
                </div>
                <div>
                  <p className="text-[var(--color-text-muted)]">Active Plan</p>
                  <p className="mt-0.5 font-medium">
                    {ev.accepted_plan_version ? `Plan v${ev.accepted_plan_version}` : "None accepted"}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap justify-end gap-2">
                {hasPlanToDelete ? (
                  <Button
                    variant="danger"
                    size="sm"
                    icon={<Trash2 className="w-3.5 h-3.5" />}
                    onClick={() => {
                      deletePlanMut.reset();
                      setDeleteTarget(ev);
                    }}
                  >
                    Delete Latest Seating Plan
                  </Button>
                ) : null}
                <Button
                  variant={isCurrent ? "secondary" : "primary"}
                  size="sm"
                  onClick={() => onSelectEvent(ev.event_id)}
                >
                  {isCurrent ? "Selected" : "Open Event"}
                </Button>
              </div>
            </Card>
          );
        })}
      </div>

      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete Latest Seating Plan?"
      >
        {deleteTarget ? (
          <div className="space-y-4">
            <p className="text-sm text-[var(--color-text-secondary)] leading-relaxed">
              This will archive the latest seating plan for <strong>{deleteTarget.name}</strong>, remove it from
              active use, clear the active finalized-plan reference, and restore the{" "}
              <strong>Generate Seating Plan</strong> button.
            </p>

            <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)] border border-[var(--color-border)] text-xs text-[var(--color-text-secondary)] space-y-1">
              <p className="font-semibold text-[var(--color-text-primary)]">Preserved automatically:</p>
              <p>All guests, family groups, tables, venue zones, constraints, audit logs, and invitation history stay intact.</p>
            </div>

            {((deleteTarget.event_id === activeEventId
              ? activeSummary?.invitations_sent_count ?? deleteTarget.invitations_sent_count
              : deleteTarget.invitations_sent_count) ?? 0) > 0 ? (
              <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-warning-bg)] border border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)] flex items-start gap-2">
                <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  <strong>Warning: Invitations have already been sent for this plan.</strong> Deleting the plan does not
                  unsend already-delivered emails; guests may need updated seating details once you generate a new plan.
                </span>
              </div>
            ) : null}

            {deletePlanMut.error ? (
              <p role="alert" className="text-xs text-[var(--color-danger-text)]">
                {deletePlanMut.error.message}
              </p>
            ) : null}

            <div className="flex justify-end gap-2 pt-1">
              <Button variant="secondary" onClick={() => setDeleteTarget(null)}>
                Cancel
              </Button>
              <Button
                variant="danger"
                loading={deletePlanMut.isPending}
                loadingText="Archiving plan..."
                onClick={() => {
                  if (!deletePlanMut.isPending) deletePlanMut.mutate(deleteTarget.event_id);
                }}
              >
                Confirm Delete Plan
              </Button>
            </div>
          </div>
        ) : null}
      </Modal>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create Wedding Event">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (createMut.isPending) return;
            if (name.trim()) createMut.mutate();
          }}
        >
          <div className="space-y-1">
            <label htmlFor="ev-name" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Event Title
            </label>
            <input
              id="ev-name"
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Kapoor Winter Sangeet"
              className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="ev-venue" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Venue
            </label>
            <input
              id="ev-venue"
              type="text"
              value={venue}
              onChange={(e) => setVenue(e.target.value)}
              placeholder="e.g. Heritage Ballroom & Heated Courtyard"
              className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label htmlFor="ev-date" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Event Date
              </label>
              <input
                id="ev-date"
                type="date"
                value={eventDate}
                onChange={(e) => setEventDate(e.target.value)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="ev-cap" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Target Capacity
              </label>
              <input
                id="ev-cap"
                type="number"
                min={1}
                value={capacity}
                onChange={(e) => setCapacity(e.target.value)}
                placeholder="400"
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
          </div>
          {createMut.error ? (
            <p className="text-xs text-[var(--color-danger-text)]">{createMut.error.message}</p>
          ) : null}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createMut.isPending} loadingText="Creating event...">
              Create Event
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
