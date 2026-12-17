import { Save } from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { PREVIEW_ZONES } from "@/features/preview/samplePreviewData";
import type { PreviewEvent } from "@/types/ui";

export function SettingsPage({ event }: { event: PreviewEvent }) {
  return (
    <div className="space-y-6">
      <SectionHeader
        title="Event Settings"
        subtitle="Configure venue zones, solver runtime budgets, partial-plan behavior, and event metadata."
        actions={<Button icon={<Save className="w-4 h-4" />}>Save Settings</Button>}
      />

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
                defaultValue={event.name}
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
                defaultValue={event.venue}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
            <div className="space-y-1.5">
              <p className="text-xs font-medium text-[var(--color-text-secondary)]">
                Configured Venue Zones
              </p>
              <div className="flex flex-wrap gap-1.5">
                {PREVIEW_ZONES.map((z) => (
                  <Badge key={z} tone="sage">
                    {z}
                  </Badge>
                ))}
              </div>
            </div>
          </div>
        </Card>

        <Card className="space-y-4">
          <h2 className="font-editorial text-lg font-semibold">Solver &amp; Policy Defaults</h2>
          <div className="space-y-3">
            <div className="space-y-1">
              <label htmlFor="set-timelimit" className="text-xs font-medium text-[var(--color-text-secondary)]">
                CP-SAT Solver Time Limit (seconds)
              </label>
              <input
                id="set-timelimit"
                type="number"
                defaultValue={15}
                min={3}
                max={45}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
            <label className="flex items-start gap-2.5 pt-1 cursor-pointer">
              <input type="checkbox" className="mt-1 accent-[var(--color-sage-strong)]" />
              <span className="text-xs text-[var(--color-text-secondary)]">
                Allow explicit <strong>Partial-Plan Mode</strong> when total confirmed guests exceed capacity (unassigned guests remain clearly listed; mandatory rules are never relaxed).
              </span>
            </label>
            <label className="flex items-start gap-2.5 cursor-pointer">
              <input type="checkbox" defaultChecked className="mt-1 accent-[var(--color-sage-strong)]" />
              <span className="text-xs text-[var(--color-text-secondary)]">
                Require organizer confirmation before promoting a newly optimized plan to active status.
              </span>
            </label>
          </div>
        </Card>
      </div>
    </div>
  );
}
