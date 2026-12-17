import { useMemo, useState } from "react";
import {
  Accessibility,
  Crown,
  Download,
  HeartHandshake,
  Lock,
  Plus,
  Search,
  Upload,
} from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { TableListSkeleton } from "@/components/Skeletons";
import { PREVIEW_GUESTS } from "@/features/preview/samplePreviewData";
import type { RsvpStatus } from "@/types/ui";

export function GuestsPage({ showSkeletons }: { showSkeletons: boolean }) {
  const [search, setSearch] = useState("");
  const [rsvpFilter, setRsvpFilter] = useState<"ALL" | RsvpStatus>("ALL");

  const filtered = useMemo(() => {
    return PREVIEW_GUESTS.filter((g) => {
      const matchesQuery =
        g.name.toLowerCase().includes(search.toLowerCase()) ||
        g.familyGroup.toLowerCase().includes(search.toLowerCase());
      const matchesRsvp = rsvpFilter === "ALL" || g.rsvpStatus === rsvpFilter;
      return matchesQuery && matchesRsvp;
    });
  }, [search, rsvpFilter]);

  if (showSkeletons) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Guest List" subtitle="Manage RSVPs, accessibility needs, and seat locks." />
        <TableListSkeleton rows={6} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Guest List"
        subtitle="Manage RSVPs, elderly warmth preferences, wheelchair clearance, and locked seats."
        actions={
          <>
            <Button variant="secondary" icon={<Upload className="w-4 h-4" />}>
              Import CSV
            </Button>
            <Button variant="secondary" icon={<Download className="w-4 h-4" />}>
              Export Safe CSV
            </Button>
            <Button icon={<Plus className="w-4 h-4" />}>Add Guest</Button>
          </>
        }
      />

      <Card className="space-y-4">
        <div className="flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-2.5" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search guest or family group..."
              aria-label="Search guest or family group"
              className="w-full h-9 pl-9 pr-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
            />
          </div>

          <div className="flex items-center gap-1.5 flex-wrap">
            {(["ALL", "CONFIRMED", "PENDING", "CANCELLED"] as const).map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => setRsvpFilter(status)}
                className={`px-3 py-1.5 text-xs font-medium rounded-full border transition-colors cursor-pointer ${
                  rsvpFilter === status
                    ? "bg-[var(--color-sage-strong)] text-white border-transparent"
                    : "bg-[var(--color-surface)] text-[var(--color-text-secondary)] border-[var(--color-border)] hover:bg-[var(--color-surface-muted)]"
                }`}
              >
                {status === "ALL" ? "All RSVPs" : status}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-[var(--color-border)] text-xs uppercase tracking-wider text-[var(--color-text-muted)]">
                <th className="py-2.5 pr-4 font-semibold">Guest</th>
                <th className="py-2.5 px-3 font-semibold">Family / Group</th>
                <th className="py-2.5 px-3 font-semibold">RSVP</th>
                <th className="py-2.5 px-3 font-semibold">Requirements</th>
                <th className="py-2.5 px-3 font-semibold">Preferred Zone</th>
                <th className="py-2.5 pl-3 font-semibold">Table</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {filtered.map((g) => (
                <tr key={g.id} className="hover:bg-[var(--color-surface-muted)]/45 transition-colors">
                  <td className="py-3 pr-4">
                    <p className="font-medium text-[var(--color-text-primary)]">{g.name}</p>
                    <p className="text-xs text-[var(--color-text-muted)]">
                      {g.id}
                      {g.dietary ? ` · ${g.dietary}` : ""}
                    </p>
                  </td>
                  <td className="py-3 px-3 text-[var(--color-text-secondary)]">{g.familyGroup}</td>
                  <td className="py-3 px-3">
                    <Badge
                      tone={
                        g.rsvpStatus === "CONFIRMED"
                          ? "success"
                          : g.rsvpStatus === "PENDING"
                            ? "warning"
                            : "danger"
                      }
                    >
                      {g.rsvpStatus}
                    </Badge>
                  </td>
                  <td className="py-3 px-3">
                    <div className="flex flex-wrap gap-1">
                      {g.requiresWheelchair ? (
                        <Badge tone="info" icon={<Accessibility className="w-3 h-3" />}>
                          Wheelchair
                        </Badge>
                      ) : null}
                      {g.isElderly ? (
                        <Badge tone="warning" icon={<HeartHandshake className="w-3 h-3" />}>
                          Elderly
                        </Badge>
                      ) : null}
                      {g.isVip ? (
                        <Badge tone="sage" icon={<Crown className="w-3 h-3" />}>
                          VIP
                        </Badge>
                      ) : null}
                      {!g.requiresWheelchair && !g.isElderly && !g.isVip ? (
                        <span className="text-xs text-[var(--color-text-muted)]">Standard</span>
                      ) : null}
                    </div>
                  </td>
                  <td className="py-3 px-3 text-xs text-[var(--color-text-secondary)]">
                    {g.preferredZone}
                  </td>
                  <td className="py-3 pl-3">
                    {g.assignedTableId ? (
                      <Badge
                        tone={g.isLocked ? "sage" : "neutral"}
                        icon={g.isLocked ? <Lock className="w-3 h-3" /> : undefined}
                      >
                        {g.assignedTableId}
                        {g.isLocked ? " Locked" : ""}
                      </Badge>
                    ) : (
                      <span className="text-xs text-[var(--color-text-muted)]">Unassigned</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
