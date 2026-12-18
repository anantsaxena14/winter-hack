import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Save, X } from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { seatingApi } from "@/services/api";
import type { EventDto } from "@/types/api";

export function SettingsPage({ event }: { event: EventDto | undefined }) {
  const qc = useQueryClient();
  const [name, setName] = useState(event?.name || "");
  const [venue, setVenue] = useState(event?.venue || "");
  const [capacity, setCapacity] = useState(event?.target_capacity ? String(event.target_capacity) : "");
  const [zones, setZones] = useState<string[]>(event?.zones || []);
  const [newZone, setNewZone] = useState("");
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  useEffect(() => {
    if (event) {
      setName(event.name);
      setVenue(event.venue);
      setCapacity(String(event.target_capacity));
      setZones(event.zones);
    }
  }, [event]);

  const updateMut = useMutation({
    mutationFn: () =>
      seatingApi.updateEvent(event!.event_id, event!.event_version, {
        name: name.trim(),
        venue: venue.trim(),
        target_capacity: Math.max(1, Number(capacity || event?.target_capacity || 420)),
        zones,
      }),
    onSuccess: (updated) => {
      setSavedNotice(`Saved settings (Event v${updated.event_version}).`);
      qc.invalidateQueries({ queryKey: ["event-summary", event?.event_id] });
      qc.invalidateQueries({ queryKey: ["events"] });
    },
  });

  if (!event) {
    return <Card className="text-sm text-[var(--color-text-secondary)]">Select an event to edit settings.</Card>;
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Event Settings"
        subtitle={`Configure venue capacity and custom zones (Optimistic concurrency version: v${event.event_version}).`}
        actions={
          <Button
            icon={<Save className="w-4 h-4" />}
            loading={updateMut.isPending}
            loadingText="Saving settings..."
            onClick={() => {
              if (!updateMut.isPending) updateMut.mutate();
            }}
          >
            Save Settings
          </Button>
        }
      />

      {savedNotice ? (
        <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-success-bg)] border border-[var(--color-success-border)] text-xs text-[var(--color-success-text)]">
          {savedNotice}
        </div>
      ) : null}
      {updateMut.error ? (
        <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-danger-bg)] border border-[var(--color-danger-border)] text-xs text-[var(--color-danger-text)]">
          {updateMut.error.message}
        </div>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="space-y-4">
          <h2 className="font-editorial text-lg font-semibold">Event &amp; Venue Metadata</h2>
          <div className="space-y-3">
            <div className="space-y-1">
              <label htmlFor="set-name" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Event Name
              </label>
              <input
                id="set-name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="set-venue" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Venue Location
              </label>
              <input
                id="set-venue"
                type="text"
                value={venue}
                onChange={(e) => setVenue(e.target.value)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="set-cap" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Target Venue Capacity
              </label>
              <input
                id="set-cap"
                type="number"
                min={1}
                placeholder="420"
                value={capacity}
                onChange={(e) => setCapacity(e.target.value)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
          </div>
        </Card>

        <Card className="space-y-4">
          <h2 className="font-editorial text-lg font-semibold">Configurable Seating Zones</h2>
          <div className="flex gap-2">
            <input
              type="text"
              value={newZone}
              onChange={(e) => setNewZone(e.target.value)}
              placeholder="Add custom zone..."
              className="flex-1 h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
            />
            <Button
              variant="secondary"
              icon={<Plus className="w-4 h-4" />}
              onClick={() => {
                const z = newZone.trim();
                if (z && !zones.includes(z)) {
                  setZones([...zones, z]);
                  setNewZone("");
                }
              }}
            >
              Add
            </Button>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {zones.map((z) => (
              <Badge key={z} tone="sage">
                <span>{z}</span>
                <button
                  type="button"
                  aria-label={`Remove ${z}`}
                  onClick={() => setZones(zones.filter((item) => item !== z))}
                  className="ml-1 hover:text-[var(--color-danger-text)] cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </Badge>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
