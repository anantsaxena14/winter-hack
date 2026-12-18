import { useMemo, useState, useEffect } from "react";
import {
  Accessibility,
  Crown,
  Download,
  HeartHandshake,
  Lock,
  Plus,
  Search,
  Trash2,
  Unlock,
  Upload,
} from "lucide-react";
import { Badge, Button, Card, Modal, SectionHeader } from "@/components/Primitives";
import { TableListSkeleton } from "@/components/Skeletons";
import { useGuestMutations, useGuests } from "@/hooks/useSeatingApi";
import { seatingApi } from "@/services/api";
import type { GuestDto, RsvpStatus } from "@/types/api";

export function GuestsPage({
  eventId,
  zones,
}: {
  eventId: string | null;
  zones: string[];
}) {
  const { data: guests = [], isLoading } = useGuests(eventId);
  const { createGuest, patchGuest, deleteGuest, importCsv } = useGuestMutations(eventId);

  const [search, setSearch] = useState("");
  const [rsvpFilter, setRsvpFilter] = useState<"ALL" | RsvpStatus>("ALL");
  const [addOpen, setAddOpen] = useState(false);
  const [csvOpen, setCsvOpen] = useState(false);
  const [csvText, setCsvText] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const pageSize = 50;
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search.trim().toLowerCase()), 150);
    return () => window.clearTimeout(timer);
  }, [search]);
  useEffect(() => setPage(0), [query, rsvpFilter, eventId]);

  // Add guest form state
  const [name, setName] = useState("");
  const [familyId, setFamilyId] = useState("");
  const [isElderly, setIsElderly] = useState(false);
  const [requiresWc, setRequiresWc] = useState(false);
  const [isVip, setIsVip] = useState(false);
  const [mandatoryWarmth, setMandatoryWarmth] = useState(false);
  const [prefZone, setPrefZone] = useState("");

  const filtered = useMemo(() => {
    const q = query;
    return guests.filter((g) => {
      const matchesQuery =
        !q ||
        g.name.toLowerCase().includes(q) ||
        g.guest_id.toLowerCase().includes(q) ||
        (g.family_id || "").toLowerCase().includes(q);
      const matchesRsvp = rsvpFilter === "ALL" || g.rsvp_status === rsvpFilter;
      return matchesQuery && matchesRsvp;
    });
  }, [guests, query, rsvpFilter]);
  const pageCount = Math.ceil(filtered.length / pageSize);
  const current = Math.max(0, Math.min(page, pageCount - 1));

  const handleExportCsv = async () => {
    if (!eventId) return;
    const csv = await seatingApi.exportGuestsCsv(eventId);
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${eventId}-guests.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleAddGuest = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || createGuest.isPending) return;
    const guestId = `G-${Date.now().toString(36).toUpperCase()}`;
    createGuest.mutate(
      {
        guest_id: guestId,
        name: name.trim(),
        family_id: familyId.trim() || null,
        rsvp_status: "CONFIRMED",
        age_category: isElderly ? "ELDER" : "ADULT",
        is_elderly: isElderly,
        requires_wheelchair: requiresWc,
        is_vip: isVip,
        mandatory_warmth: mandatoryWarmth,
        preferred_zone: prefZone || null,
      },
      {
        onSuccess: () => {
          setAddOpen(false);
          setName("");
          setFamilyId("");
          setIsElderly(false);
          setRequiresWc(false);
          setIsVip(false);
          setMandatoryWarmth(false);
          setPrefZone("");
        },
      }
    );
  };

  if (!eventId) {
    return (
      <Card className="text-sm text-[var(--color-text-secondary)]">
        Create or select a wedding event first to manage guests.
      </Card>
    );
  }

  if (isLoading) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Guest List" subtitle="Manage RSVPs, accessibility needs, and seat locks." />
        <TableListSkeleton rows={8} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title={`Guest List (${guests.length})`}
        subtitle="Manage RSVPs, elderly warmth preferences, wheelchair clearance, CSV import/export, and seat locks."
        actions={
          <>
            <Button variant="secondary" icon={<Upload className="w-4 h-4" />} onClick={() => setCsvOpen(true)}>
              Import CSV
            </Button>
            <Button variant="secondary" icon={<Download className="w-4 h-4" />} onClick={handleExportCsv}>
              Export Safe CSV
            </Button>
            <Button icon={<Plus className="w-4 h-4" />} onClick={() => setAddOpen(true)}>
              Add Guest
            </Button>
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
              placeholder="Search guest, ID, or family group..."
              aria-label="Search guest, ID, or family group"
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
                {status === "ALL" ? `All (${guests.length})` : status}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-[var(--color-border)] text-xs uppercase tracking-wider text-[var(--color-text-muted)]">
                <th className="py-2.5 pr-4 font-semibold">Guest</th>
                <th className="py-2.5 px-3 font-semibold">Family</th>
                <th className="py-2.5 px-3 font-semibold">RSVP</th>
                <th className="py-2.5 px-3 font-semibold">Requirements</th>
                <th className="py-2.5 px-3 font-semibold">Table</th>
                <th className="py-2.5 pl-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {filtered.slice(current * pageSize, (current + 1) * pageSize).map((g: GuestDto) => (
                <tr key={g.guest_id} className="hover:bg-[var(--color-surface-muted)]/45 transition-colors">
                  <td className="py-2.5 pr-4">
                    <p className="font-medium text-[var(--color-text-primary)]">{g.name}</p>
                    <p className="text-xs text-[var(--color-text-muted)]">
                      {g.guest_id}
                      {g.preferred_zone ? ` · Pref: ${g.preferred_zone}` : ""}
                    </p>
                  </td>
                  <td className="py-2.5 px-3 text-xs text-[var(--color-text-secondary)]">
                    {g.family_id || "—"}
                  </td>
                  <td className="py-2.5 px-3">
                    <select
                      aria-label={`RSVP for ${g.name}`}
                      value={g.rsvp_status}
                      onChange={(e) =>
                        patchGuest.mutate({
                          guestId: g.guest_id,
                          patch: { rsvp_status: e.target.value as RsvpStatus },
                        })
                      }
                      className="h-7 px-2 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] text-xs font-medium"
                    >
                      <option value="CONFIRMED">CONFIRMED</option>
                      <option value="PENDING">PENDING</option>
                      <option value="CANCELLED">CANCELLED</option>
                    </select>
                  </td>
                  <td className="py-2.5 px-3">
                    <div className="flex flex-wrap gap-1">
                      {g.requires_wheelchair ? (
                        <Badge tone="info" icon={<Accessibility className="w-3 h-3" />}>
                          Wheelchair
                        </Badge>
                      ) : null}
                      {g.is_elderly ? (
                        <Badge tone={g.mandatory_warmth ? "danger" : "warning"} icon={<HeartHandshake className="w-3 h-3" />}>
                          {g.mandatory_warmth ? "Elder (Warm Req)" : "Elderly"}
                        </Badge>
                      ) : null}
                      {g.is_vip ? (
                        <Badge tone="sage" icon={<Crown className="w-3 h-3" />}>
                          VIP
                        </Badge>
                      ) : null}
                      {!g.requires_wheelchair && !g.is_elderly && !g.is_vip ? (
                        <span className="text-xs text-[var(--color-text-muted)]">Standard</span>
                      ) : null}
                    </div>
                  </td>
                  <td className="py-2.5 px-3">
                    {g.assigned_table_id ? (
                      <Badge tone={g.is_locked ? "sage" : "neutral"} icon={g.is_locked ? <Lock className="w-3 h-3" /> : undefined}>
                        {g.assigned_table_id}
                      </Badge>
                    ) : (
                      <span className="text-xs text-[var(--color-text-muted)]">Unassigned</span>
                    )}
                  </td>
                  <td className="py-2.5 pl-3 text-right">
                    <div className="inline-flex items-center gap-1">
                      {g.assigned_table_id ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={g.is_locked ? `Unlock ${g.name}` : `Lock ${g.name}`}
                          icon={g.is_locked ? <Lock className="w-3.5 h-3.5" /> : <Unlock className="w-3.5 h-3.5" />}
                          onClick={() =>
                            patchGuest.mutate({
                              guestId: g.guest_id,
                              patch: { is_locked: !g.is_locked },
                            })
                          }
                        />
                      ) : null}
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete ${g.name}`}
                        icon={<Trash2 className="w-3.5 h-3.5" />}
                        onClick={() => deleteGuest.mutate(g.guest_id)}
                      />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {pageCount > 1 ? (
          <nav aria-label="Guest pages" className="flex justify-center items-center gap-3 pt-2">
            <Button variant="secondary" size="sm" disabled={current === 0}
              onClick={() => setPage(current - 1)}>Previous</Button>
            <span aria-live="polite" className="text-xs">Page {current + 1} of {pageCount} - {filtered.length} guests</span>
            <Button variant="secondary" size="sm" disabled={current + 1 >= pageCount}
              onClick={() => setPage(current + 1)}>Next</Button>
          </nav>
        ) : null}
      </Card>

      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Wedding Guest">
        <form className="space-y-4" onSubmit={handleAddGuest}>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label htmlFor="g-name" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Guest Name
              </label>
              <input
                id="g-name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="g-fam" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Family / Group ID
              </label>
              <input
                id="g-fam"
                value={familyId}
                onChange={(e) => setFamilyId(e.target.value)}
                placeholder="e.g. FAM-001"
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label htmlFor="g-zone" className="text-xs font-medium text-[var(--color-text-secondary)]">
              Preferred Zone
            </label>
            <select
              id="g-zone"
              value={prefZone}
              onChange={(e) => setPrefZone(e.target.value)}
              className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
            >
              <option value="">No preference</option>
              {zones.map((z) => (
                <option key={z} value={z}>
                  {z}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-2 text-xs">
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={isElderly} onChange={(e) => setIsElderly(e.target.checked)} />
              Elderly Guest
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={requiresWc} onChange={(e) => setRequiresWc(e.target.checked)} />
              Requires Wheelchair
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={isVip} onChange={(e) => setIsVip(e.target.checked)} />
              VIP Guest
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={mandatoryWarmth} onChange={(e) => setMandatoryWarmth(e.target.checked)} />
              Mandatory Warmth
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setAddOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={createGuest.isPending} loadingText="Saving guest...">
              Save Guest
            </Button>
          </div>
        </form>
      </Modal>

      <Modal open={csvOpen} onClose={() => setCsvOpen(false)} title="Import Guests from CSV">
        <div className="space-y-3">
          <p className="text-xs text-[var(--color-text-secondary)]">
            Paste CSV with headers <code>guest_id,name,family_id,rsvp_status,is_elderly,requires_wheelchair,is_vip</code>.
          </p>
          <textarea
            rows={7}
            value={csvText}
            onChange={(e) => setCsvText(e.target.value)}
            placeholder={"guest_id,name,family_id,rsvp_status,is_elderly,requires_wheelchair,is_vip\nG-9001,Kiran Joshi,FAM-NEW,CONFIRMED,true,false,false"}
            className="w-full p-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] font-mono text-xs"
          />
          {importCsv.error ? (
            <p className="text-xs text-[var(--color-danger-text)]">{importCsv.error.message}</p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setCsvOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={!csvText.trim()}
              loading={importCsv.isPending}
              loadingText="Importing CSV..."
              onClick={() =>
                importCsv.mutate(csvText, {
                  onSuccess: () => {
                    setCsvOpen(false);
                    setCsvText("");
                  },
                })
              }
            >
              Import CSV
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
