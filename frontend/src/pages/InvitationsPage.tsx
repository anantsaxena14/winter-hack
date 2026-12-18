import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Eye,
  FileImage,
  FileText,
  Mail,
  RotateCcw,
  Save,
  Send,
  Trash2,
  TriangleAlert,
  Upload,
} from "lucide-react";
import { Badge, Button, Card, SectionHeader } from "@/components/Primitives";
import { TableListSkeleton } from "@/components/Skeletons";
import { seatingApi } from "@/services/api";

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

export function InvitationsPage({
  eventId,
  organizerEmail,
}: {
  eventId: string | null;
  organizerEmail: string;
}) {
  const qc = useQueryClient();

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

  const refreshInvitations = () => {
    qc.invalidateQueries({ queryKey: ["invitation-template", eventId] });
    qc.invalidateQueries({ queryKey: ["invitation-preview", eventId] });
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
      refreshInvitations();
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
        `Uploaded custom design "${res.invitation_config.custom_template_filename}". Guests will receive your card alongside personalized seating details.`
      );
      refreshInvitations();
    },
    onError: (err: Error) => {
      setUploadError(err.message);
    },
  });

  const removeCustomMut = useMutation({
    mutationFn: () => seatingApi.deleteCustomTemplate(eventId!),
    onSuccess: () => {
      setUploadError(null);
      setTemplateNotice("Custom template removed and restored to the default ivory & sage wedding invitation.");
      refreshInvitations();
    },
  });

  const testSendMut = useMutation({
    mutationFn: () => seatingApi.sendTestInvitation(eventId!, testEmail.trim(), selectedTargetKey || null),
    onSuccess: (res) => {
      setTestResult({ status: res.email_delivery.status, note: res.email_delivery.note });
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

  if (!eventId) {
    return (
      <Card className="text-sm text-[var(--color-text-secondary)]">
        Create or select a wedding event first to design and preview invitations.
      </Card>
    );
  }

  if (loadingTemplate) {
    return (
      <div className="space-y-6">
        <SectionHeader title="Invitation Studio & Preview" subtitle="Configure default or custom invitations and preview guest seating details." />
        <TableListSkeleton rows={6} />
      </div>
    );
  }

  const cfg = templateState?.invitation_config;
  const hasCustom = Boolean(templateState?.has_custom_template);
  const customAsset = previewData?.custom_asset;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Invitation Studio & Preview"
        subtitle="Customize the responsive wedding invitation or upload your own PNG/JPG/PDF card while keeping seating details accurate."
        actions={
          <Badge tone={previewData?.is_finalized ? "success" : "warning"}>
            {previewData?.is_finalized
              ? `Finalized Plan v${previewData.plan_version}`
              : "Previewing Draft / Unfinalized Seating"}
          </Badge>
        }
      />

      {templateNotice ? (
        <Card className="bg-[var(--color-success-bg)] border-[var(--color-success-border)] text-xs text-[var(--color-success-text)]">
          {templateNotice}
        </Card>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 space-y-5">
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
              Upload your own wedding card (PNG, JPG/JPEG, or PDF up to 3 MB). We attach or embed your artwork and
              always pair it with personalized guest/family seating details automatically.
            </p>

            {uploadError ? (
              <p role="alert" className="p-2.5 rounded-[var(--radius-sm)] bg-[var(--color-danger-bg)] border border-[var(--color-danger-border)] text-xs text-[var(--color-danger-text)]">
                {uploadError}
              </p>
            ) : null}

            <div className="flex flex-wrap items-center gap-2">
              <label className="inline-flex items-center gap-2 px-3.5 h-9 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] hover:bg-[var(--color-surface-muted)] text-xs font-medium cursor-pointer">
                <Upload className="w-3.5 h-3.5" />
                <span>
                  {uploadMut.isPending
                    ? "Uploading..."
                    : hasCustom
                      ? "Replace Custom Template"
                      : "Upload PNG / JPG / PDF"}
                </span>
                <input
                  type="file"
                  accept=".png,.jpg,.jpeg,.pdf"
                  disabled={uploadMut.isPending}
                  onChange={handleFileChange}
                  className="sr-only"
                />
              </label>

              {hasCustom ? (
                <>
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<RotateCcw className="w-3.5 h-3.5" />}
                    loading={saveConfigMut.isPending}
                    onClick={() => saveConfigMut.mutate("DEFAULT")}
                  >
                    Restore Default
                  </Button>
                  <Button
                    variant="danger"
                    size="sm"
                    icon={<Trash2 className="w-3.5 h-3.5" />}
                    loading={removeCustomMut.isPending}
                    loadingText="Removing..."
                    onClick={() => removeCustomMut.mutate()}
                  >
                    Remove File
                  </Button>
                </>
              ) : null}
            </div>

            {hasCustom && cfg ? (
              <div className="p-3 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface-muted)]/50 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold truncate">{cfg.custom_template_filename}</span>
                  <span className="text-[var(--color-text-muted)]">
                    {cfg.custom_template_size_bytes
                      ? `${Math.round(cfg.custom_template_size_bytes / 1024)} KB`
                      : cfg.custom_template_content_type}
                  </span>
                </div>
                {customAsset ? (
                  customAsset.content_type?.startsWith("image/") ? (
                    <img
                      src={customAsset.data_url}
                      alt="Uploaded custom wedding invitation"
                      className="max-h-48 rounded-[var(--radius-sm)] border border-[var(--color-border)] mx-auto object-contain"
                    />
                  ) : (
                    <div className="space-y-1.5">
                      <iframe
                        src={customAsset.data_url}
                        title="Uploaded PDF invitation card"
                        className="w-full h-48 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-white"
                      />
                    </div>
                  )
                ) : null}
              </div>
            ) : null}
          </Card>

          <Card className="space-y-3">
            <h2 className="font-editorial text-lg font-semibold">Event &amp; Seating Message</h2>
            <div className="space-y-1">
              <label htmlFor="inv-time" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Event Time
              </label>
              <input
                id="inv-time"
                value={eventTime}
                onChange={(e) => setEventTime(e.target.value)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="inv-venue" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Venue Address (blank = event venue)
              </label>
              <input
                id="inv-venue"
                value={venueAddress}
                onChange={(e) => setVenueAddress(e.target.value)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="inv-msg" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Personalized Message
              </label>
              <textarea
                id="inv-msg"
                rows={3}
                value={customMessage}
                onChange={(e) => setCustomMessage(e.target.value)}
                className="w-full p-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-xs"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="inv-arrival" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Arrival &amp; Hospitality Note
              </label>
              <textarea
                id="inv-arrival"
                rows={2}
                value={arrivalInstructions}
                onChange={(e) => setArrivalInstructions(e.target.value)}
                className="w-full p-2.5 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-xs"
              />
            </div>
            <Button
              icon={<Save className="w-4 h-4" />}
              loading={saveConfigMut.isPending}
              loadingText="Saving template..."
              onClick={() => saveConfigMut.mutate(undefined)}
            >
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
                  Sensitive solver notes, conflicts, VIP tags, and age/medical flags are never included.
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setPreviewTab("html")}
                  className={`px-3 py-1.5 text-xs rounded-[var(--radius-sm)] border cursor-pointer ${
                    previewTab === "html"
                      ? "bg-[var(--color-sage-strong)] text-white border-transparent"
                      : "bg-[var(--color-surface)] border-[var(--color-border)]"
                  }`}
                >
                  HTML Email
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewTab("text")}
                  className={`px-3 py-1.5 text-xs rounded-[var(--radius-sm)] border cursor-pointer ${
                    previewTab === "text"
                      ? "bg-[var(--color-sage-strong)] text-white border-transparent"
                      : "bg-[var(--color-surface)] border-[var(--color-border)]"
                  }`}
                >
                  Plain Text
                </button>
              </div>
            </div>

            {previewData?.warnings?.length ? (
              <div className="p-3 rounded-[var(--radius-sm)] bg-[var(--color-warning-bg)] border border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)] flex items-start gap-2">
                <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                <span>{previewData.warnings.join(" ")}</span>
              </div>
            ) : null}

            <div className="space-y-1">
              <label htmlFor="preview-recipient" className="text-xs font-medium text-[var(--color-text-secondary)]">
                Preview As Guest / Family Recipient
              </label>
              <select
                id="preview-recipient"
                value={selectedTargetKey || previewData?.selected_target?.target_key || ""}
                onChange={(e) => setSelectedTargetKey(e.target.value)}
                className="w-full h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] text-sm"
              >
                {previewData?.available_targets?.length ? (
                  previewData.available_targets.map((t) => (
                    <option key={t.target_key} value={t.target_key}>
                      [{t.kind === "FAMILY" ? `Family · ${t.covered_count} seated` : "Individual"}] {t.recipient_label}
                      {t.recipient_email ? ` (${t.recipient_email})` : ""}
                    </option>
                  ))
                ) : (
                  <option value="">Sample Guest Preview</option>
                )}
              </select>
            </div>

            {loadingPreview || !previewData ? (
              <p role="status" className="text-xs text-[var(--color-text-muted)]">
                Rendering live preview...
              </p>
            ) : previewTab === "html" ? (
              <iframe
                srcDoc={previewData.html_body}
                sandbox=""
                title="Wedding Invitation Email Preview"
                className="w-full h-[540px] rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[#F7F6F0]"
              />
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
              Send a single test email using the active template ({cfg?.mode || "DEFAULT"}) and selected preview
              recipient via Amazon SES.
            </p>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                type="email"
                aria-label="Test recipient email address"
                value={testEmail}
                onChange={(e) => setTestEmail(e.target.value)}
                placeholder="your-verified@email.com"
                className="flex-1 h-9 px-3 rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] text-sm"
              />
              <Button
                icon={<Send className="w-3.5 h-3.5" />}
                disabled={!testEmail.trim()}
                loading={testSendMut.isPending}
                loadingText="Sending test..."
                onClick={() => testSendMut.mutate()}
              >
                Send Test Email
              </Button>
            </div>
            {testSendMut.error ? (
              <p role="alert" className="text-xs text-[var(--color-danger-text)]">
                {testSendMut.error.message}
              </p>
            ) : null}
            {testResult ? (
              <div
                className={`p-3 rounded-[var(--radius-sm)] border text-xs flex items-start gap-2 ${
                  testResult.status === "ACCEPTED_BY_SES"
                    ? "bg-[var(--color-success-bg)] border-[var(--color-success-border)] text-[var(--color-success-text)]"
                    : "bg-[var(--color-warning-bg)] border-[var(--color-warning-border)] text-[var(--color-warning-text)]"
                }`}
              >
                <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  <strong>{testResult.status}:</strong> {testResult.note}
                </span>
              </div>
            ) : null}
          </Card>
        </div>
      </div>
    </div>
  );
}
