import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Calendar, CheckCircle2, MapPin, Plus, Users } from "lucide-react";
import { Badge, Button, Card, Modal, SectionHeader } from "@/components/Primitives";
import { seatingApi } from "@/services/api";
import type { EventDto } from "@/types/api";

interface EventsPageProps {
  events: EventDto[];
  activeEventId: string | null;
  onSelectEvent: (id: string) => void;
  openCreateRequested?: boolean;
  onConsumeCreateRequest?: () => void;
}

export function EventsPage({
  events,
  activeEventId,
  onSelectEvent,
  openCreateRequested = false,
  onConsumeCreateRequest,
}: EventsPageProps) {
  const qc = useQueryClient();
  const [modalOpen, setModalOpen] = useState(openCreateRequested);
  const [name, setName] = useState("");
  const [eventDate, setEventDate] = useState("2026-12-22");
  const [venue, setVenue] = useState("Heritage Ballroom & Heated Courtyard");
  const [capacity, setCapacity] = useState(420);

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
        event_date: eventDate,
        venue: venue.trim(),
        target_capacity: Number(capacity),
      }),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["events"] });
      setModalOpen(false);
      setName("");
      onSelectEvent(created.event_id);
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

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {events.map((ev) => {
          const isCurrent = ev.event_id === activeEventId;
          return (
            <Card
              key={ev.event_id}
              className={`space-y-4 transition-colors ${
                isCurrent ? "border-[var(--color-sage)] bg-[var(--color-surface)]" : ""
              }`}
            >
              <div className="flex items-start justify-between gap-3">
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

              <div className="flex justify-end">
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
              className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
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
                onChange={(e) => setCapacity(Number(e.target.value))}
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
