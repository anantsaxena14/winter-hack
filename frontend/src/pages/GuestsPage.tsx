import { useEffect, useMemo, useState } from "react";
import {
  Accessibility,
  AlertCircle,
  CheckCircle2,
  Crown,
  Download,
  HeartHandshake,
  Lock,
  Mail,
  Pencil,
  Plus,
  Search,
  Trash2,
  TriangleAlert,
  Unlock,
  Upload,
  Users,
} from "lucide-react";
import { Badge, Button, Card, Modal, SectionHeader } from "@/components/Primitives";
import { TableListSkeleton } from "@/components/Skeletons";
import { useGuestMutations, useGuestReadiness, useGuests } from "@/hooks/useSeatingApi";
import { seatingApi } from "@/services/api";
import type { GuestDto, RsvpStatus } from "@/types/api";
import { evaluateGuestEmailRequirementClient, isValidEmailAddress } from "@/utils/guestValidation";

export function GuestsPage({
  eventId,
  zones,
}: {
  eventId: string | null;
  zones: string[];
}) {
  const { data: guests = [], isLoading } = useGuests(eventId);
  const { data: readiness } = useGuestReadiness(eventId);
  const { createGuest, patchGuest, deleteGuest, setFamilyRepresentative, importCsv } =
    useGuestMutations(eventId);

  const [search, setSearch] = useState("");
  const [rsvpFilter, setRsvpFilter] = useState<"ALL" | RsvpStatus>("ALL");
  const [formOpen, setFormOpen] = useState(false);
  const [editingGuest, setEditingGuest] = useState<GuestDto | null>(null);
  const [csvOpen, setCsvOpen] = useState(false);
  const [csvText, setCsvText] = useState("");
  const [showFamilies, setShowFamilies] = useState(false);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const pageSize = 50;

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search.trim().toLowerCase()), 150);
    return () => window.clearTimeout(timer);
  }, [search]);
  useEffect(() => setPage(0), [query, rsvpFilter, eventId]);

  // Unified Add / Edit guest form state
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [familyId, setFamilyId] = useState("");
  const [inviteIndividually, setInviteIndividually] = useState(false);
  const [isFamilyRep, setIsFamilyRep] = useState(false);
  const [rsvpStatus, setRsvpStatus] = useState<RsvpStatus>("CONFIRMED");
  const [isElderly, setIsElderly] = useState(false);
  const [requiresWc, setRequiresWc] = useState(false);
  const [isVip, setIsVip] = useState(false);
  const [mandatoryWarmth, setMandatoryWarmth] = useState(false);
  const [prefZone, setPrefZone] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const resetFormState = () => {
    setEditingGuest(null);
    setName("");
    setEmail("");
    setFamilyId("");
    setInviteIndividually(false);
    setIsFamilyRep(false);
    setRsvpStatus("CONFIRMED");
    setIsElderly(false);
    setRequiresWc(false);
    setIsVip(false);
    setMandatoryWarmth(false);
    setPrefZone("");
    setFormError(null);
  };

  const openAddModal = () => {
    resetFormState();
    setFormOpen(true);
  };

  const openEditModal = (guest: GuestDto) => {
    setEditingGuest(guest);
    setName(guest.name);
    setEmail(guest.email || "");
    setFamilyId(guest.family_id || "");
    setInviteIndividually(Boolean(guest.invite_individually));
    setIsFamilyRep(Boolean(guest.is_family_representative));
    setRsvpStatus(guest.rsvp_status);
    setIsElderly(guest.is_elderly);
    setRequiresWc(guest.requires_wheelchair);
    setIsVip(guest.is_vip);
    setMandatoryWarmth(guest.mandatory_warmth);
    setPrefZone(guest.preferred_zone || "");
    setFormError(null);
    setFormOpen(true);
  };

  const emailRequirement = useMemo(
    () =>
      evaluateGuestEmailRequirementClient(
        {
          guestId: editingGuest?.guest_id ?? null,
          email,
          familyId,
          inviteIndividually,
          isFamilyRepresentative: isFamilyRep,
          rsvpStatus,
        },
        guests
      ),
    [editingGuest?.guest_id, email, familyId, inviteIndividually, isFamilyRep, rsvpStatus, guests]
  );

  const blockingGuestIds = useMemo(
    () => new Set(readiness?.blocking_guest_ids ?? []),
    [readiness]
  );

  const filtered = useMemo(() => {
    const q = query;
    return guests.filter((g) => {
      const matchesQuery =
        !q ||
        g.name.toLowerCase().includes(q) ||
        g.guest_id.toLowerCase().includes(q) ||
        (g.email || "").toLowerCase().includes(q) ||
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

  const isSavingGuest = createGuest.isPending || patchGuest.isPending;

  const submitGuestForm = (saveAsDraft: boolean) => {
    if (!name.trim() || isSavingGuest) return;
    setFormError(null);

    const trimmedEmail = email.trim();
    if (trimmedEmail && !isValidEmailAddress(trimmedEmail)) {
      setFormError("Please enter a valid email address (for example, guest@example.com).");
      return;
    }

    if (!saveAsDraft && emailRequirement.required && !trimmedEmail) {
      setFormError(`${emailRequirement.reason} Enter an email or use "Save as Draft".`);
      return;
    }

    const payload = {
      name: name.trim(),
      email: trimmedEmail || null,
      family_id: familyId.trim() || null,
      invite_individually: inviteIndividually,
      is_family_representative: Boolean(familyId.trim() && !inviteIndividually && isFamilyRep),
      rsvp_status: rsvpStatus,
      age_category: isElderly ? ("ELDER" as const) : ("ADULT" as const),
      is_elderly: isElderly,
      requires_wheelchair: requiresWc,
      is_vip: isVip,
      mandatory_warmth: mandatoryWarmth,
      preferred_zone: prefZone || null,
      enforce_email_validation: !saveAsDraft,
      save_as_draft: saveAsDraft,
    };

    const onDone = () => {
      setFormOpen(false);
      resetFormState();
    };
    const onFail = (err: Error) => {
      setFormError(err.message);
    };

    if (editingGuest) {
      patchGuest.mutate(
        { guestId: editingGuest.guest_id, patch: payload },
        { onSuccess: onDone, onError: onFail }
      );
    } else {
      createGuest.mutate(
        {
          guest_id: `G-${Date.now().toString(36).toUpperCase()}`,
          ...payload,
        },
        { onSuccess: onDone, onError: onFail }
      );
    }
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
        <SectionHeader title="Guest List" subtitle="Manage RSVPs, invitation contacts, accessibility needs, and seat locks." />
        <TableListSkeleton rows={8} />
      </div>
    );
  }

  const multiMemberFamilies = (readiness?.families ?? []).filter((f) => f.total_active > 1);

  return (
    <div className="space-y-6">
      <SectionHeader
        title={`Guest List (${guests.length})`}
        subtitle="Manage RSVPs, invitation recipients, family representatives, accessibility needs, and seat locks."
        actions={
          <>
            <Button variant="secondary" icon={<Upload className="w-4 h-4" />} onClick={() => setCsvOpen(true)}>
              Import CSV
            </Button>
            <Button variant="secondary" icon={<Download className="w-4 h-4" />} onClick={handleExportCsv}>
              Export Safe CSV
            </Button>
            <Button icon={<Plus className="w-4 h-4" />} onClick={openAddModal}>
              Add Guest
            </Button>
          </>
        }
      />

      {readiness ? (
        <Card className="space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div className="flex items-center gap-2.5 flex-wrap">
              <Badge
                tone={readiness.ready ? "success" : "warning"}
                icon={readiness.ready ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
              >
                {readiness.ready
                  ? "Invitation Recipients Ready"
                  : `${readiness.draft_count} Draft / Incomplete Requirement(s)`}
              </Badge>
              <span className="text-xs text-[var(--color-text-secondary)]">
                {readiness.ready
                  ? "Every active guest or family group has a valid invitation recipient."
                  : "Incomplete guest records are preserved as drafts, but invitation dispatch is blocked until resolved."}
              </span>
            </div>

            {multiMemberFamilies.length > 0 ? (
              <Button
                variant="secondary"
                size="sm"
                icon={<Users className="w-3.5 h-3.5" />}
                onClick={() => setShowFamilies((v) => !v)}
              >
                {showFamilies
                  ? "Hide Family Representatives"
                  : `Manage Family Representatives (${multiMemberFamilies.length})`}
              </Button>
            ) : null}
          </div>

          {!readiness.ready && (readiness.blocking_guests.length > 0 || readiness.family_issues.length > 0) ? (
            <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-warning-bg)] border border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)] space-y-1">
              {readiness.blocking_guests.slice(0, 4).map((bg) => (
                <p key={bg.guest_id}>
                  <strong>{bg.name}:</strong> {bg.reason}
                </p>
              ))}
              {readiness.family_issues.slice(0, 4).map((fi) => (
                <p key={fi.family_id}>
                  <strong>Family {fi.family_id}:</strong> {fi.reason}
                </p>
              ))}
              {readiness.blocking_guests.length + readiness.family_issues.length > 8 ? (
                <p>And more incomplete items in the guest list below.</p>
              ) : null}
            </div>
          ) : null}

          {readiness.duplicate_email_warnings.length > 0 ? (
            <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-info-bg)] border border-[var(--color-info-border)] text-xs text-[var(--color-info-text)] space-y-1">
              {readiness.duplicate_email_warnings.map((w) => (
                <p key={w.email} className="flex items-start gap-1.5">
                  <TriangleAlert className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{w.message}</span>
                </p>
              ))}
            </div>
          ) : null}

          {showFamilies && multiMemberFamilies.length > 0 ? (
            <div className="pt-2 border-t border-[var(--color-border)] grid grid-cols-1 md:grid-cols-2 gap-3">
              {multiMemberFamilies.map((fam) => {
                const members = guests.filter(
                  (g) => g.rsvp_status !== "CANCELLED" && (g.family_id || "").trim() === fam.family_id
                );
                const eligibleReps = members.filter(
                  (m) => !m.invite_individually && isValidEmailAddress(m.email)
                );
                return (
                  <div
                    key={fam.family_id}
                    className="p-3 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface-muted)]/45 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold">{fam.family_id}</span>
                        <Badge tone={fam.valid ? "sage" : "warning"}>
                          {fam.mode === "ALL_INDIVIDUAL"
                            ? "All Individual"
                            : fam.mode === "MIXED"
                              ? "Mixed Invite"
                              : "Combined Family"}
                        </Badge>
                      </div>
                      <span className="text-xs text-[var(--color-text-muted)]">
                        {fam.combined_count} combined · {fam.individual_count} individual
                      </span>
                    </div>

                    <p className="text-xs text-[var(--color-text-secondary)]">{fam.status_reason}</p>

                    {fam.combined_count > 0 ? (
                      <div className="flex items-center gap-2">
                        <label
                          htmlFor={`rep-${fam.family_id}`}
                          className="text-xs font-medium text-[var(--color-text-secondary)] shrink-0"
                        >
                          Representative:
                        </label>
                        <select
                          id={`rep-${fam.family_id}`}
                          value={fam.representative_guest_id || ""}
                          disabled={eligibleReps.length === 0 || setFamilyRepresentative.isPending}
                          onChange={(e) => {
                            if (e.target.value) {
                              setFamilyRepresentative.mutate({
                                familyId: fam.family_id,
                                guestId: e.target.value,
                              });
                            }
                          }}
                          className="flex-1 h-8 px-2 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-xs"
                        >
                          {eligibleReps.length === 0 ? (
                            <option value="">No combined member has a valid email</option>
                          ) : (
                            eligibleReps.map((m) => (
                              <option key={m.guest_id} value={m.guest_id}>
                                {m.name} ({m.email})
                              </option>
                            ))
                          )}
                        </select>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          ) : null}
        </Card>
      ) : null}

      <Card className="space-y-4">
        <div className="flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 text-[var(--color-text-muted)] absolute left-3 top-2.5" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search guest, email, ID, or family group..."
              aria-label="Search guest, email, ID, or family group"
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
                <th className="py-2.5 pr-4 font-semibold">Guest &amp; Contact</th>
                <th className="py-2.5 px-3 font-semibold">Family / Invite</th>
                <th className="py-2.5 px-3 font-semibold">RSVP</th>
                <th className="py-2.5 px-3 font-semibold">Requirements</th>
                <th className="py-2.5 px-3 font-semibold">Table</th>
                <th className="py-2.5 pl-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {filtered.slice(current * pageSize, (current + 1) * pageSize).map((g: GuestDto) => {
                const isDraftMissing = blockingGuestIds.has(g.guest_id);
                return (
                  <tr key={g.guest_id} className="hover:bg-[var(--color-surface-muted)]/45 transition-colors">
                    <td className="py-2.5 pr-4">
                      <div className="flex items-center gap-2 flex-wrap">
                        <p className="font-medium text-[var(--color-text-primary)]">{g.name}</p>
                        {isDraftMissing ? (
                          <Badge tone="warning" icon={<AlertCircle className="w-3 h-3" />}>
                            Draft
                          </Badge>
                        ) : null}
                      </div>
                      <p className="text-xs text-[var(--color-text-muted)] flex items-center gap-1.5 flex-wrap">
                        <span>{g.guest_id}</span>
                        {g.email ? (
                          <span className="inline-flex items-center gap-1 text-[var(--color-text-secondary)]">
                            <Mail className="w-3 h-3" aria-hidden="true" />
                            {g.email}
                          </span>
                        ) : (
                          <span>· No email</span>
                        )}
                        {g.preferred_zone ? `· Pref: ${g.preferred_zone}` : ""}
                      </p>
                    </td>
                    <td className="py-2.5 px-3 text-xs text-[var(--color-text-secondary)]">
                      <div className="space-y-1">
                        <p>{g.family_id || "Independent"}</p>
                        <div className="flex flex-wrap gap-1">
                          {g.invite_individually ? (
                            <Badge tone="info">Individual</Badge>
                          ) : g.is_family_representative ? (
                            <Badge tone="sage">Family Rep</Badge>
                          ) : g.family_id ? (
                            <Badge tone="neutral">Family</Badge>
                          ) : (
                            <Badge tone="neutral">Individual</Badge>
                          )}
                        </div>
                      </div>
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
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Edit ${g.name}`}
                          icon={<Pencil className="w-3.5 h-3.5" />}
                          onClick={() => openEditModal(g)}
                        />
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
                );
              })}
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

      <Modal
        open={formOpen}
        onClose={() => {
          setFormOpen(false);
          resetFormState();
        }}
        title={editingGuest ? `Edit Guest — ${editingGuest.name}` : "Add Wedding Guest"}
      >
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            submitGuestForm(false);
          }}
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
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
                onChange={(e) => {
                  setFamilyId(e.target.value);
                  if (!e.target.value.trim()) setIsFamilyRep(false);
                }}
                placeholder="e.g. FAM-001 (blank = independent)"
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="g-email" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Email Address
              </label>
              <Badge tone={emailRequirement.required ? "warning" : "neutral"}>
                {emailRequirement.required ? "Required" : "Optional"}
              </Badge>
            </div>
            <input
              id="g-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="guest@example.com"
              className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
            />
            <p className="text-xs text-[var(--color-text-secondary)]">{emailRequirement.reason}</p>
          </div>

          {emailRequirement.sharedWithNames.length > 0 ? (
            <div className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-warning-bg)] border border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)] flex items-start gap-2">
              <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
              <span>
                Shared email address also used by {emailRequirement.sharedWithNames.join(", ")}. Confirm whether
                separate invitations are intended.
              </span>
            </div>
          ) : null}

          <div className="space-y-2 p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)]/60 border border-[var(--color-border)] text-xs">
            <label className="flex items-start gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={inviteIndividually}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setInviteIndividually(checked);
                  if (checked) setIsFamilyRep(false);
                }}
                className="mt-0.5 accent-[var(--color-sage-strong)]"
              />
              <span>
                <strong>Invite individually</strong> — send this guest their own personal invitation instead of
                including them in a combined family invitation.
              </span>
            </label>

            {familyId.trim() && !inviteIndividually ? (
              <label className="flex items-start gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={isFamilyRep}
                  onChange={(e) => setIsFamilyRep(e.target.checked)}
                  className="mt-0.5 accent-[var(--color-sage-strong)]"
                />
                <span>
                  Designate as representative for family <strong>{familyId.trim()}</strong>
                </span>
              </label>
            ) : null}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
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

            <div className="space-y-1">
              <label htmlFor="g-rsvp" className="text-xs font-medium text-[var(--color-text-secondary)]">
                RSVP Status
              </label>
              <select
                id="g-rsvp"
                value={rsvpStatus}
                onChange={(e) => setRsvpStatus(e.target.value as RsvpStatus)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              >
                <option value="CONFIRMED">CONFIRMED</option>
                <option value="PENDING">PENDING</option>
                <option value="CANCELLED">CANCELLED</option>
              </select>
            </div>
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

          {formError ? (
            <p role="alert" className="text-xs text-[var(--color-danger-text)]">
              {formError}
            </p>
          ) : null}

          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setFormOpen(false);
                resetFormState();
              }}
            >
              Cancel
            </Button>
            {emailRequirement.required && !email.trim() ? (
              <Button
                type="button"
                variant="secondary"
                loading={isSavingGuest}
                loadingText="Saving draft..."
                onClick={() => submitGuestForm(true)}
              >
                Save as Draft
              </Button>
            ) : null}
            <Button type="submit" loading={isSavingGuest} loadingText="Saving guest...">
              {editingGuest ? "Update Guest" : "Save Guest"}
            </Button>
          </div>
        </form>
      </Modal>

      <Modal open={csvOpen} onClose={() => setCsvOpen(false)} title="Import Guests from CSV">
        <div className="space-y-3">
          <p className="text-xs text-[var(--color-text-secondary)]">
            Paste CSV with headers{" "}
            <code>guest_id,name,email,family_id,invite_individually,rsvp_status,is_elderly,requires_wheelchair,is_vip</code>.
          </p>
          <textarea
            rows={7}
            value={csvText}
            onChange={(e) => setCsvText(e.target.value)}
            placeholder={
              "guest_id,name,email,family_id,invite_individually,rsvp_status,is_elderly,requires_wheelchair,is_vip\n" +
              "G-9001,Kiran Joshi,kiran@example.com,FAM-NEW,false,CONFIRMED,true,false,false"
            }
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
