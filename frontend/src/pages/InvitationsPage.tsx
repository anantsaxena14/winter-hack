import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Eye,
  FileImage,
  FileText,
  History,
  Mail,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
  Trash2,
  TriangleAlert,
  Upload,
  UserCheck,
  Users,
} from "lucide-react";
import { Badge, Button, Card, Modal, SectionHeader, StatCard } from "@/components/Primitives";
import { TableListSkeleton } from "@/components/Skeletons";
import { useGuestMutations, useGuests } from "@/hooks/useSeatingApi";
import { seatingApi } from "@/services/api";
import type { DispatchState, InvitationRecipientDto } from "@/types/api";
import { isValidEmailAddress } from "@/utils/guestValidation";

const MAX_UPLOAD_BYTES = 3 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".png", ".jpg", ".jpeg", ".pdf"];

function readFileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const res = String(reader.result || "");
      resolve(res.includes(",") ? res.split(",", 2)[1] : res);
    };
    reader.onerror = () => reject(new Error("Could not read selected file."));
    reader.readAsDataURL(file);
  });
}

function dispatchBadge(state: DispatchState) {
  switch (state) {
    case "SENT_CURRENT":
      return <Badge tone="success" icon={<CheckCircle2 className="w-3 h-3" />}>Accepted by SES</Badge>;
    case "UNCHANGED_ALREADY_SENT":
      return <Badge tone="sage" icon={<CheckCircle2 className="w-3 h-3" />}>Already Sent (Unchanged)</Badge>;
    case "UPDATE_NEEDED":
      return <Badge tone="warning" icon={<TriangleAlert className="w-3 h-3" />}>Seating Updated</Badge>;
    case "FAILED":
      return <Badge tone="danger" icon={<AlertCircle className="w-3 h-3" />}>Failed</Badge>;
    case "PENDING":
    default:
      return <Badge tone="neutral" icon={<Clock className="w-3 h-3" />}>Pending</Badge>;
  }
}

export function InvitationsPage({
  eventId,
  organizerEmail,
}: {
  eventId: string | null;
  organizerEmail: string;
}) {
  const qc = useQueryClient();
  const { data: allGuests = [] } = useGuests(eventId);
  const { setFamilyRepresentative } = useGuestMutations(eventId);

  const [activeTab, setActiveTab] = useState<"dispatch" | "template" | "history">("dispatch");
  const [recipientFilter, setRecipientFilter] = useState<"ALL" | "ACTIONABLE" | "SENT" | "FAILED">("ALL");
  const [confirmModalMode, setConfirmModalMode] = useState<
    "PENDING_AND_AFFECTED" | "AFFECTED_ONLY" | null
  >(null);
  const [dispatchBanner, setDispatchBanner] = useState<string | null>(null);

  const { data: overview, isLoading: loadingOverview } = useQuery({
    queryKey: ["invitation-overview", eventId],
    queryFn: () => seatingApi.getInvitationDispatchOverview(eventId!),
    enabled: Boolean(eventId),
  });

  const { data: templateState, isLoading: loadingTemplate } = useQuery({
    queryKey: ["invitation-template", eventId],
    queryFn: () => seatingApi.getInvitationTemplate(eventId!),
    enabled: Boolean(eventId),
  });

  const [selectedTargetKey, setSelectedTargetKey] = useState<string>("");
  const [previewTab, setPreviewTab] = useState<"html" | "text">("html");
  const [testEmail, setTestEmail] = useState(organizerEmail || "");

  const [eventTime, setEventTime] = useState("6:30 PM IST");
  const [venueAddress, setVenueAddress] = useState("");
  const [customMessage, setCustomMessage] = useState("");
  const [arrivalInstructions, setArrivalInstructions] = useState("");
  const [rsvpInstructions, setRsvpInstructions] = useState("");
  const [templateNotice, setTemplateNotice] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<{ status: string; note: string } | null>(null);

  useEffect(() => {
    if (templateState?.invitation_config) {
      const c = templateState.invitation_config;
      setEventTime(c.event_time);
      setVenueAddress(c.venue_address);
      setCustomMessage(c.custom_message);
      setArrivalInstructions(c.arrival_instructions);
      setRsvpInstructions(c.rsvp_instructions);
    }
  }, [templateState]);

  const { data: previewData, isLoading: loadingPreview, refetch: refetchPreview } = useQuery({
    queryKey: ["invitation-preview", eventId, selectedTargetKey],
    queryFn: () => seatingApi.previewInvitation(eventId!, selectedTargetKey || null),
    enabled: Boolean(eventId),
  });

  const invalidateAllInvitationQueries = () => {
    qc.invalidateQueries({ queryKey: ["invitation-overview", eventId] });
    qc.invalidateQueries({ queryKey: ["invitation-template", eventId] });
    qc.invalidateQueries({ queryKey: ["invitation-preview", eventId] });
    qc.invalidateQueries({ queryKey: ["event-summary", eventId] });
    qc.invalidateQueries({ queryKey: ["events"] });
    void refetchPreview();
  };

  const saveConfigMut = useMutation({
    mutationFn: (modeOverride?: "DEFAULT" | "CUSTOM") =>
      seatingApi.updateInvitationTemplate(eventId!, {
        mode: modeOverride ?? templateState?.invitation_config.mode ?? "DEFAULT",
        event_time: eventTime,
        venue_address: venueAddress,
        custom_message: customMessage,
        arrival_instructions: arrivalInstructions,
        rsvp_instructions: rsvpInstructions,
      }),
    onSuccess: () => {
      setTemplateNotice("Invitation design settings saved without altering your seating plan.");
      invalidateAllInvitationQueries();
    },
  });

  const uploadMut = useMutation({
    mutationFn: async (file: File) => {
      const base64 = await readFileAsBase64(file);
      return seatingApi.uploadCustomTemplate(eventId!, {
        filename: file.name,
        content_type: file.type,
        data_base64: base64,
      });
    },
    onSuccess: (res) => {
      setUploadError(null);
      setTemplateNotice(
        `Uploaded custom design "${res.invitation_config.custom_template_filename}".`
      );
      invalidateAllInvitationQueries();
    },
    onError: (err: Error) => setUploadError(err.message),
  });

  const removeCustomMut = useMutation({
    mutationFn: () => seatingApi.deleteCustomTemplate(eventId!),
    onSuccess: () => {
      setUploadError(null);
      setTemplateNotice("Custom template removed and restored to the default ivory & sage wedding invitation.");
      invalidateAllInvitationQueries();
    },
  });

  const testSendMut = useMutation({
    mutationFn: () => seatingApi.sendTestInvitation(eventId!, testEmail.trim(), selectedTargetKey || null),
    onSuccess: (res) => {
      setTestResult({ status: res.email_delivery.status, note: res.email_delivery.note });
    },
  });

  const dispatchMut = useMutation({
    mutationFn: (mode: "PENDING_AND_AFFECTED" | "AFFECTED_ONLY") => {
      const idem = `dispatch-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      return seatingApi.dispatchInvitations(
        eventId!,
        { dispatch_mode: mode, confirm_dispatch: true },
        idem
      );
    },
    onSuccess: (res) => {
      setConfirmModalMode(null);
      setDispatchBanner(
        `Plan v${res.plan_version}: ${res.accepted} accepted by Amazon SES, ${res.skipped} duplicate(s) skipped, ${res.failed} failed.`
      );
      invalidateAllInvitationQueries();
    },
  });

  const retryMut = useMutation({
    mutationFn: () => {
      const idem = `retry-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      return seatingApi.retryFailedInvitations(eventId!, idem);
    },
    onSuccess: (res) => {
      setDispatchBanner(
        `Retry finished for Plan v${res.plan_version}: ${res.accepted} accepted by SES, ${res.failed} remaining failed.`
      );
      invalidateAllInvitationQueries();
    },
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploadError(null);
    const lower = file.name.toLowerCase();
    if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
      setUploadError("Unsupported file type. Please choose a PNG, JPG/JPEG, or PDF file.");
      return;
    }
    if (file.size === 0 || file.size > MAX_UPLOAD_BYTES) {
      setUploadError("File must be non-empty and 3 MB or smaller.");
      return;
    }
    uploadMut.mutate(file);
  };

  const filteredRecipients = useMemo(() => {
    const list = overview?.recipients ?? [];
    return list.filter((r) => {
      if (recipientFilter === "ACTIONABLE") {
        return r.dispatch_state === "PENDING" || r.dispatch_state === "UPDATE_NEEDED";
      }
      if (recipientFilter === "SENT") {
        return r.dispatch_state === "SENT_CURRENT" || r.dispatch_state === "UNCHANGED_ALREADY_SENT";
      }
      if (recipientFilter === "FAILED") {
        return r.dispatch_state === "FAILED";
      }
      return true;
    });
  }, [overview?.recipients, recipientFilter]);

  if (!eventId) {
    return (
      <Card className="text-sm text-[var(--color-text-secondary)]">
        Create or select a wedding event first to manage invitation templates and dispatch.
      </Card>
    );
  }

  if (loadingOverview || loadingTemplate) {
    return (
      <div data-theme="ceremonial" className="space-y-6">
        <SectionHeader title="Invitations & Amazon SES Dispatch" subtitle="Loading recipients, templates, and SES history..." />
        <TableListSkeleton rows={6} />
      </div>
    );
  }

  const stats = overview?.stats;
  const cfg = templateState?.invitation_config;
  const hasCustom = Boolean(templateState?.has_custom_template);
  const customAsset = previewData?.custom_asset;
  const canSendBatch = Boolean(overview?.can_dispatch && (stats?.pending_invitations ?? 0) > 0);
  const canSendAffected = Boolean(overview?.can_dispatch && (stats?.affected_updates ?? 0) > 0);
  const canRetryFailed = Boolean(overview?.can_dispatch && (stats?.failed_invitations ?? 0) > 0);

  const modalTargetsCount =
    confirmModalMode === "AFFECTED_ONLY"
      ? stats?.affected_updates ?? 0
      : stats?.pending_invitations ?? 0;

  return (
    <div data-theme="ceremonial" className="space-y-6">
      <SectionHeader
        title="Invitations & Amazon SES Dispatch"
        subtitle="Preview recipients, manage family representatives, and explicitly dispatch finalized seating invitations."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {canRetryFailed ? (
              <Button
                variant="secondary"
                icon={<RefreshCw className="w-4 h-4" />}
                loading={retryMut.isPending}
                loadingText="Retrying failed..."
                onClick={() => retryMut.mutate()}
              >
                Retry Failed ({stats?.failed_invitations})
              </Button>
            ) : null}
            {canSendAffected ? (
              <Button
                variant="secondary"
                icon={<Send className="w-4 h-4" />}
                onClick={() => setConfirmModalMode("AFFECTED_ONLY")}
              >
                Send Updates Only ({stats?.affected_updates})
              </Button>
            ) : null}
            <Button
              icon={<Send className="w-4 h-4" />}
              disabled={!canSendBatch}
              onClick={() => setConfirmModalMode("PENDING_AND_AFFECTED")}
            >
              Review &amp; Send Invitations ({stats?.pending_invitations ?? 0})
            </Button>
          </div>
        }
      />

      {overview?.block_reason ? (
        <Card className="bg-[var(--color-warning-bg)] border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)] flex items-start gap-2">
          <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
          <div>
            <p className="font-semibold">Batch invitation dispatch paused</p>
            <p className="mt-0.5">{overview.block_reason}</p>
          </div>
        </Card>
      ) : null}

      {dispatchBanner ? (
        <Card className="bg-[var(--color-success-bg)] border-[var(--color-success-border)] text-xs text-[var(--color-success-text)]">
          {dispatchBanner}
        </Card>
      ) : null}

      {dispatchMut.error ? (
        <Card className="bg-[var(--color-danger-bg)] border-[var(--color-danger-border)] text-xs text-[var(--color-danger-text)]">
          {dispatchMut.error.message}
        </Card>
      ) : null}

      {stats ? (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
          <StatCard label="Guests Covered" value={stats.total_guests_covered} icon={<Users className="w-4 h-4" />} />
          <StatCard label="Individual" value={stats.individual_invitations} icon={<UserCheck className="w-4 h-4" />} />
          <StatCard label="Family" value={stats.family_invitations} icon={<Users className="w-4 h-4" />} />
          <StatCard
            label="Pending / Updates"
            value={stats.pending_invitations}
            detail={stats.affected_updates > 0 ? `${stats.affected_updates} seating changed` : "Ready to send"}
            tone={stats.pending_invitations > 0 ? "warning" : "success"}
            icon={<Clock className="w-4 h-4" />}
          />
          <StatCard label="Accepted by SES" value={stats.accepted_by_ses} tone="success" icon={<CheckCircle2 className="w-4 h-4" />} />
          <StatCard
            label="Failed"
            value={stats.failed_invitations}
            tone={stats.failed_invitations > 0 ? "danger" : "neutral"}
            icon={<AlertCircle className="w-4 h-4" />}
          />
          <StatCard
            label="Confirmed Inbox"
            value={stats.confirmed_deliveries}
            detail="Via SES delivery events"
            tone="sage"
            icon={<Mail className="w-4 h-4" />}
          />
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2 border-b border-[var(--color-border)] pb-2">
        {(
          [
            { id: "dispatch", label: `Recipients & Dispatch (${overview?.recipients.length ?? 0})`, icon: <Send className="w-3.5 h-3.5" /> },
            { id: "template", label: "Template & Live Preview", icon: <Eye className="w-3.5 h-3.5" /> },
            { id: "history", label: `Invitation History (${overview?.history.length ?? 0})`, icon: <History className="w-3.5 h-3.5" /> },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-[var(--radius-sm)] border transition-colors cursor-pointer ${
              activeTab === tab.id
                ? "bg-[var(--color-sage-strong)] text-white border-transparent"
                : "bg-[var(--color-surface)] text-[var(--color-text-secondary)] border-[var(--color-border)] hover:bg-[var(--color-surface-muted)]"
            }`}
          >
            {tab.icon}
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      {activeTab === "dispatch" && (
        <Card className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <h2 className="font-editorial text-lg font-semibold">Resolved Recipients</h2>
              <p className="text-xs text-[var(--color-text-secondary)]">
                Combined families receive one envelope via their selected representative; individual guests receive separate messages without duplicates.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(["ALL", "ACTIONABLE", "SENT", "FAILED"] as const).map((flt) => (
                <button
                  key={flt}
                  type="button"
                  onClick={() => setRecipientFilter(flt)}
                  className={`px-3 py-1 text-xs rounded-full border cursor-pointer ${
                    recipientFilter === flt
                      ? "bg-[var(--color-sage-strong)] text-white border-transparent"
                      : "bg-[var(--color-surface)] text-[var(--color-text-secondary)] border-[var(--color-border)]"
                  }`}
                >
                  {flt === "ALL" ? "All" : flt === "ACTIONABLE" ? "Pending / Updates" : flt === "SENT" ? "Sent" : "Failed"}
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-sm">
              <thead>
                <tr className="border-b border-[var(--color-border)] text-xs uppercase tracking-wider text-[var(--color-text-muted)]">
                  <th className="py-2.5 pr-3 font-semibold">Recipient</th>
                  <th className="py-2.5 px-3 font-semibold">Mode &amp; Representative</th>
                  <th className="py-2.5 px-3 font-semibold">Assigned Seating</th>
                  <th className="py-2.5 px-3 font-semibold">Status</th>
                  <th className="py-2.5 pl-3 font-semibold text-right">Preview</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {filteredRecipients.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-6 text-center text-xs text-[var(--color-text-muted)]">
                      No recipients match this filter.
                    </td>
                  </tr>
                ) : (
                  filteredRecipients.map((r: InvitationRecipientDto) => {
                    const eligibleReps =
                      r.kind === "FAMILY" && r.family_id
                        ? allGuests.filter(
                            (g) =>
                              g.rsvp_status !== "CANCELLED" &&
                              (g.family_id || "").trim() === r.family_id &&
                              !g.invite_individually &&
                              isValidEmailAddress(g.email)
                          )
                        : [];

                    return (
                      <tr key={r.target_key} className="align-top hover:bg-[var(--color-surface-muted)]/35">
                        <td className="py-3 pr-3">
                          <p className="font-medium text-[var(--color-text-primary)]">{r.recipient_label}</p>
                          <p className="text-xs text-[var(--color-text-muted)]">
                            {r.recipient_email || "Missing recipient email"}
                          </p>
                        </td>
                        <td className="py-3 px-3 text-xs space-y-1.5">
                          <Badge tone={r.kind === "FAMILY" ? "sage" : "info"}>
                            {r.kind === "FAMILY" ? `Combined Family (${r.covered_guest_ids.length})` : "Individual"}
                          </Badge>
                          {r.kind === "FAMILY" && r.family_id && eligibleReps.length > 0 ? (
                            <div>
                              <select
                                aria-label={`Representative for ${r.family_id}`}
                                value={r.representative_guest_id || ""}
                                disabled={setFamilyRepresentative.isPending}
                                onChange={(e) => {
                                  if (e.target.value) {
                                    setFamilyRepresentative.mutate(
                                      { familyId: r.family_id!, guestId: e.target.value },
                                      { onSuccess: invalidateAllInvitationQueries }
                                    );
                                  }
                                }}
                                className="mt-1 h-7 px-2 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-xs"
                              >
                                {eligibleReps.map((rep) => (
                                  <option key={rep.guest_id} value={rep.guest_id}>
                                    Rep: {rep.name} ({rep.email})
                                  </option>
                                ))}
                              </select>
                            </div>
                          ) : null}
                        </td>
                        <td className="py-3 px-3 text-xs space-y-1">
                          {r.seating_rows.map((sr) => (
                            <p key={sr.guest_id}>
                              <span className="font-medium">{sr.guest_name}:</span> {sr.table_name} ({sr.zone})
                            </p>
                          ))}
                          {r.previous_seating_rows.length > 0 ? (
                            <p className="text-[11px] text-[var(--color-warning-text)]">
                              Previously:{" "}
                              {r.previous_seating_rows
                                .map((pr) => `${pr.guest_name} -> ${pr.table_name}`)
                                .join(", ")}
                            </p>
                          ) : null}
                        </td>
                        <td className="py-3 px-3">{dispatchBadge(r.dispatch_state)}</td>
                        <td className="py-3 pl-3 text-right">
                          <Button
                            variant="secondary"
                            size="sm"
                            icon={<Eye className="w-3.5 h-3.5" />}
                            onClick={() => {
                              setSelectedTargetKey(r.target_key);
                              setActiveTab("template");
                            }}
                          >
                            Preview
                          </Button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {activeTab === "template" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 space-y-5">
            {templateNotice ? (
              <Card className="bg-[var(--color-success-bg)] border-[var(--color-success-border)] text-xs text-[var(--color-success-text)]">
                {templateNotice}
              </Card>
            ) : null}

            <Card className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-editorial text-lg font-semibold">Template Mode</h2>
                <Badge tone="sage">{cfg?.mode === "CUSTOM" ? "Custom Design Active" : "Default Design Active"}</Badge>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => saveConfigMut.mutate("DEFAULT")}
                  className={`p-3 rounded-[var(--radius-sm)] border text-left text-xs transition-colors cursor-pointer ${
                    cfg?.mode !== "CUSTOM"
                      ? "bg-[var(--color-surface-sage)] border-[var(--color-sage)] text-[var(--color-sage-strong)] font-semibold"
                      : "bg-[var(--color-surface)] border-[var(--color-border)] text-[var(--color-text-secondary)]"
                  }`}
                >
                  <FileText className="w-4 h-4 mb-1" />
                  Default Ivory &amp; Sage
                </button>
                <button
                  type="button"
                  disabled={!hasCustom}
                  onClick={() => {
                    if (hasCustom) saveConfigMut.mutate("CUSTOM");
                  }}
                  className={`p-3 rounded-[var(--radius-sm)] border text-left text-xs transition-colors ${
                    hasCustom ? "cursor-pointer" : "opacity-55 cursor-not-allowed"
                  } ${
                    cfg?.mode === "CUSTOM"
                      ? "bg-[var(--color-surface-sage)] border-[var(--color-sage)] text-[var(--color-sage-strong)] font-semibold"
                      : "bg-[var(--color-surface)] border-[var(--color-border)] text-[var(--color-text-secondary)]"
                  }`}
                >
                  <FileImage className="w-4 h-4 mb-1" />
                  Custom Uploaded Card
                </button>
              </div>
            </Card>

            <Card className="space-y-4">
              <h2 className="font-editorial text-lg font-semibold">Custom Invitation Design (Optional)</h2>
              <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
                Upload your own wedding card (PNG, JPG/JPEG, or PDF up to 3 MB). We attach/embed your design and include personalized seating details cleanly.
              </p>
              {uploadError ? (
                <p role="alert" className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-danger-bg)] border border-[var(--color-danger-border)] text-xs text-[var(--color-danger-text)]">
                  {uploadError}
                </p>
              ) : null}
              <div className="flex flex-wrap items-center gap-2">
                <label className="inline-flex items-center gap-2 px-3.5 h-9 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] hover:bg-[var(--color-surface-muted)] text-xs font-medium cursor-pointer">
                  <Upload className="w-3.5 h-3.5" />
                  <span>{uploadMut.isPending ? "Uploading..." : hasCustom ? "Replace Template" : "Upload PNG / JPG / PDF"}</span>
                  <input type="file" accept=".png,.jpg,.jpeg,.pdf" disabled={uploadMut.isPending} onChange={handleFileChange} className="sr-only" />
                </label>
                {hasCustom ? (
                  <>
                    <Button variant="secondary" size="sm" icon={<RotateCcw className="w-3.5 h-3.5" />} loading={saveConfigMut.isPending} onClick={() => saveConfigMut.mutate("DEFAULT")}>
                      Restore Default
                    </Button>
                    <Button variant="danger" size="sm" icon={<Trash2 className="w-3.5 h-3.5" />} loading={removeCustomMut.isPending} loadingText="Removing..." onClick={() => removeCustomMut.mutate()}>
                      Remove File
                    </Button>
                  </>
                ) : null}
              </div>
              {hasCustom && cfg && customAsset ? (
                <div className="p-3 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface-muted)]/50 space-y-2 text-xs">
                  <p className="font-semibold truncate">{cfg.custom_template_filename}</p>
                  {customAsset.content_type?.startsWith("image/") ? (
                    <img src={customAsset.data_url} alt="Uploaded wedding invitation" className="max-h-48 rounded-[var(--radius-sm)] border border-[var(--color-border)] mx-auto object-contain" />
                  ) : (
                    <iframe src={customAsset.data_url} title="Uploaded PDF invitation" className="w-full h-48 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-white" />
                  )}
                </div>
              ) : null}
            </Card>

            <Card className="space-y-3">
              <h2 className="font-editorial text-lg font-semibold">Event &amp; Seating Message</h2>
              <div className="space-y-1">
                <label htmlFor="inv-time" className="text-xs font-medium text-[var(--color-text-secondary)]">Event Time</label>
                <input id="inv-time" value={eventTime} onChange={(e) => setEventTime(e.target.value)} className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm" />
              </div>
              <div className="space-y-1">
                <label htmlFor="inv-venue" className="text-xs font-medium text-[var(--color-text-secondary)]">Venue Address</label>
                <input id="inv-venue" value={venueAddress} onChange={(e) => setVenueAddress(e.target.value)} className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm" />
              </div>
              <div className="space-y-1">
                <label htmlFor="inv-msg" className="text-xs font-medium text-[var(--color-text-secondary)]">Personalized Message</label>
                <textarea id="inv-msg" rows={3} value={customMessage} onChange={(e) => setCustomMessage(e.target.value)} className="w-full p-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-xs" />
              </div>
              <div className="space-y-1">
                <label htmlFor="inv-arrival" className="text-xs font-medium text-[var(--color-text-secondary)]">Arrival &amp; Hospitality Note</label>
                <textarea id="inv-arrival" rows={2} value={arrivalInstructions} onChange={(e) => setArrivalInstructions(e.target.value)} className="w-full p-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-xs" />
              </div>
              <Button icon={<Save className="w-4 h-4" />} loading={saveConfigMut.isPending} loadingText="Saving template..." onClick={() => saveConfigMut.mutate(undefined)}>
                Save Template Content
              </Button>
            </Card>
          </div>

          <div className="lg:col-span-7 space-y-5">
            <Card className="space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div>
                  <h2 className="font-editorial text-lg font-semibold flex items-center gap-2">
                    <Eye className="w-4 h-4 text-[var(--color-sage-strong)]" />
                    Live Personalized Preview
                  </h2>
                  <p className="text-xs text-[var(--color-text-secondary)]">
                    Sensitive solver reasons, conflicts, VIP tags, and age/medical flags are excluded.
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <button type="button" onClick={() => setPreviewTab("html")} className={`px-3 py-1.5 text-xs rounded-[var(--radius-sm)] border cursor-pointer ${previewTab === "html" ? "bg-[var(--color-sage-strong)] text-white border-transparent" : "bg-[var(--color-surface)] border-[var(--color-border)]"}`}>HTML Email</button>
                  <button type="button" onClick={() => setPreviewTab("text")} className={`px-3 py-1.5 text-xs rounded-[var(--radius-sm)] border cursor-pointer ${previewTab === "text" ? "bg-[var(--color-sage-strong)] text-white border-transparent" : "bg-[var(--color-surface)] border-[var(--color-border)]"}`}>Plain Text</button>
                </div>
              </div>

              {previewData?.warnings?.length ? (
                <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-warning-bg)] border border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)] flex items-start gap-2">
                  <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{previewData.warnings.join(" ")}</span>
                </div>
              ) : null}

              <div className="space-y-1">
                <label htmlFor="preview-recipient" className="text-xs font-medium text-[var(--color-text-secondary)]">Preview As Guest / Family Recipient</label>
                <select id="preview-recipient" value={selectedTargetKey || previewData?.selected_target?.target_key || ""} onChange={(e) => setSelectedTargetKey(e.target.value)} className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm">
                  {previewData?.available_targets?.length ? (
                    previewData.available_targets.map((t) => (
                      <option key={t.target_key} value={t.target_key}>
                        [{t.kind === "FAMILY" ? `Family · ${t.covered_count}` : "Individual"}] {t.recipient_label}
                        {t.recipient_email ? ` (${t.recipient_email})` : ""}
                      </option>
                    ))
                  ) : (
                    <option value="">Sample Guest Preview</option>
                  )}
                </select>
              </div>

              {loadingPreview || !previewData ? (
                <p role="status" className="text-xs text-[var(--color-text-muted)]">Rendering live preview...</p>
              ) : previewTab === "html" ? (
                <iframe srcDoc={previewData.html_body} sandbox="" title="Wedding Invitation Email Preview" className="w-full h-[540px] rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[#F7F6F0]" />
              ) : (
                <pre className="p-4 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface-muted)] text-xs font-mono whitespace-pre-wrap leading-relaxed max-h-[540px] overflow-auto">
                  {`Subject: ${previewData.subject}\n\n${previewData.text_body}`}
                </pre>
              )}
            </Card>

            <Card className="space-y-3">
              <h2 className="font-editorial text-lg font-semibold flex items-center gap-2">
                <Mail className="w-4 h-4 text-[var(--color-sage-strong)]" />
                Send Test Invitation
              </h2>
              <p className="text-xs text-[var(--color-text-secondary)]">
                In AWS SES Sandbox mode (<code>ap-southeast-2</code>), emails can only be delivered to AWS-verified
                test recipients (such as <code>anantsaxena860@gmail.com</code>) until the recipient verifies their
                address or SES Production Access is enabled.
              </p>
              <div className="flex flex-col sm:flex-row gap-2">
                <input type="email" aria-label="Test recipient email address" value={testEmail} onChange={(e) => setTestEmail(e.target.value)} placeholder="your-verified@email.com" className="flex-1 h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm" />
                <Button icon={<Send className="w-3.5 h-3.5" />} disabled={!testEmail.trim()} loading={testSendMut.isPending} loadingText="Sending test..." onClick={() => testSendMut.mutate()}>
                  Send Test Email
                </Button>
              </div>
              {testSendMut.error ? <p role="alert" className="text-xs text-[var(--color-danger-text)]">{testSendMut.error.message}</p> : null}
              {testResult ? (
                <div className={`p-3 rounded-[var(--radius-sm)] border text-xs flex items-start gap-2 ${testResult.status === "ACCEPTED_BY_SES" ? "bg-[var(--color-success-bg)] border-[var(--color-success-border)] text-[var(--color-success-text)]" : "bg-[var(--color-warning-bg)] border-[var(--color-warning-border)] text-[var(--color-warning-text)]"}`}>
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                  <span><strong>{testResult.status}:</strong> {testResult.note}</span>
                </div>
              ) : null}
            </Card>
          </div>
        </div>
      )}

      {activeTab === "history" && (
        <Card className="space-y-4">
          <h2 className="font-editorial text-lg font-semibold">SES Invitation Dispatch History</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-sm">
              <thead>
                <tr className="border-b border-[var(--color-border)] text-xs uppercase tracking-wider text-[var(--color-text-muted)]">
                  <th className="py-2 pr-3 font-semibold">Plan</th>
                  <th className="py-2 px-3 font-semibold">Recipient</th>
                  <th className="py-2 px-3 font-semibold">Mode</th>
                  <th className="py-2 px-3 font-semibold">Status</th>
                  <th className="py-2 px-3 font-semibold">Attempts</th>
                  <th className="py-2 pl-3 font-semibold">SES Message ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)] text-xs">
                {overview?.history.length ? (
                  overview.history.map((rec) => (
                    <tr key={`${rec.plan_version}-${rec.target_key}`}>
                      <td className="py-2.5 pr-3 font-medium">
                        v{rec.plan_version}
                        {rec.is_seating_update ? " (Update)" : ""}
                      </td>
                      <td className="py-2.5 px-3">
                        <p className="font-medium text-[var(--color-text-primary)]">{rec.recipient_label}</p>
                        <p className="text-[var(--color-text-muted)]">{rec.recipient_email}</p>
                      </td>
                      <td className="py-2.5 px-3">
                        {rec.kind} · {rec.template_mode}
                      </td>
                      <td className="py-2.5 px-3">
                        <Badge tone={rec.status === "ACCEPTED_BY_SES" || rec.status === "DELIVERED" ? "success" : "danger"}>
                          {rec.status}
                        </Badge>
                      </td>
                      <td className="py-2.5 px-3 tabular-nums">{rec.send_attempts}</td>
                      <td className="py-2.5 pl-3 font-mono text-[11px] text-[var(--color-text-muted)]">
                        {rec.ses_message_id || rec.status_note}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-[var(--color-text-muted)]">
                      No invitations dispatched yet for this event.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal
        open={confirmModalMode !== null}
        onClose={() => setConfirmModalMode(null)}
        title={
          confirmModalMode === "AFFECTED_ONLY"
            ? "Send Seating Updates to Affected Recipients?"
            : "Confirm Invitation Dispatch via Amazon SES"
        }
      >
        <div className="space-y-4 text-sm">
          <p className="text-[var(--color-text-secondary)] leading-relaxed">
            You are about to send <strong>{modalTargetsCount}</strong> personalized invitation email(s) using{" "}
            <strong>Finalized Plan v{overview?.finalized_plan_version}</strong> ({cfg?.mode || "DEFAULT"} template).
          </p>
          <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-surface-muted)] border border-[var(--color-border)] text-xs text-[var(--color-text-secondary)] space-y-1">
            <p>Duplicate-send protection is active: unaffected recipients who already received identical seating details are skipped automatically.</p>
            <p>In SES Sandbox mode, unverified recipient addresses return <code>FAILED</code> without blocking the rest of the batch.</p>
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button variant="secondary" onClick={() => setConfirmModalMode(null)}>
              Cancel
            </Button>
            <Button
              loading={dispatchMut.isPending}
              loadingText="Sending invitations..."
              onClick={() => {
                if (confirmModalMode && !dispatchMut.isPending) dispatchMut.mutate(confirmModalMode);
              }}
            >
              Confirm &amp; Send ({modalTargetsCount})
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
