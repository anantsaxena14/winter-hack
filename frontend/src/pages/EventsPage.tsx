import { useState } from "react";
import { Calendar, CheckCircle2, MapPin, Plus, Users } from "lucide-react";
import { Badge, Button, Card, Modal, SectionHeader } from "@/components/Primitives";
import type { PreviewEvent } from "@/types/ui";

interface EventsPageProps {
  events: PreviewEvent[];
  activeEventId: string;
  onSelectEvent: (id: string) => void;
}

export function EventsPage({ events, activeEventId, onSelectEvent }: EventsPageProps) {
  const [modalOpen, setModalOpen] = useState(false);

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
          const isCurrent = ev.id === activeEventId;
          return (
            <Card
              key={ev.id}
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
                  <Badge tone="neutral">Saved</Badge>
                )}
              </div>

              <div className="grid grid-cols-3 gap-2 pt-2 border-t border-[var(--color-border)] text-xs">
                <div>
                  <p className="text-[var(--color-text-muted)]">Date</p>
                  <p className="mt-0.5 font-medium flex items-center gap-1">
                    <Calendar className="w-3.5 h-3.5 text-[var(--color-sage)]" />
                    {ev.date}
                  </p>
                </div>
                <div>
                  <p className="text-[var(--color-text-muted)]">Confirmed</p>
                  <p className="mt-0.5 font-medium flex items-center gap-1">
                    <Users className="w-3.5 h-3.5 text-[var(--color-sage)]" />
                    {ev.confirmedGuests} / {ev.availableSeats} seats
                  </p>
                </div>
                <div>
                  <p className="text-[var(--color-text-muted)]">Plan Version</p>
                  <p className="mt-0.5 font-medium">v{ev.activePlanVersion} · {ev.satisfactionScore}%</p>
                </div>
              </div>

              <div className="flex justify-end">
                <Button
                  variant={isCurrent ? "secondary" : "primary"}
                  size="sm"
                  onClick={() => onSelectEvent(ev.id)}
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
            setModalOpen(false);
          }}
        >
          <div className="space-y-1">
            <label htmlFor="ev-name" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Event Title
            </label>
            <input
              id="ev-name"
              type="text"
              placeholder="e.g. Kapoor Winter Sangeet"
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
                defaultValue="2026-12-22"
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
                defaultValue={420}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Save Event Layout</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
