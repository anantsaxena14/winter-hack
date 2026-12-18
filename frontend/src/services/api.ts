import type {
  ConstraintDto,
  EmailDeliveryDto,
  EventDto,
  EventSummaryDto,
  GuestDto,
  GuestWritePayload,
  InvitationDispatchOverviewDto,
  InvitationPreviewDto,
  InvitationReadinessDto,
  InvitationTemplateStateDto,
  OptimizationJobDto,
  PlanMode,
  RelationshipDto,
  SeatingPlanDto,
  TableDto,
  ValidateMoveResponse,
} from "@/types/api";
import { getFreshIdToken } from "./auth";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:3001").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = await getFreshIdToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  const text = await res.text();
  if (!res.ok) {
    try {
      const errBody = JSON.parse(text);
      const errObj = errBody.error || {};
      throw new ApiError(res.status, errObj.code || "API_ERROR", errObj.message || text);
    } catch (e) {
      if (e instanceof ApiError) throw e;
      throw new ApiError(res.status, "API_ERROR", text || res.statusText);
    }
  }

  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("text/csv")) {
    return text as unknown as T;
  }
  return (text ? JSON.parse(text) : {}) as T;
}

export const seatingApi = {
  listEvents: async (): Promise<EventDto[]> => {
    const res = await apiRequest<{ items: EventDto[] }>("/events");
    return res.items;
  },

  createEvent: (payload: { name: string; event_date: string; venue?: string; target_capacity?: number }) =>
    apiRequest<EventDto>("/events", { method: "POST", body: JSON.stringify(payload) }),

  getEventSummary: (eventId: string) =>
    apiRequest<EventSummaryDto>(`/events/${eventId}`),

  updateEvent: (eventId: string, expectedVersion: number, updates: Record<string, unknown>) =>
    apiRequest<EventDto>(`/events/${eventId}`, {
      method: "PATCH",
      body: JSON.stringify({ ...updates, expected_event_version: expectedVersion }),
    }),

  listAllGuests: async (eventId: string): Promise<GuestDto[]> => {
    const all: GuestDto[] = [];
    let cursor: string | null = null;
    do {
      const qs: string = cursor ? `?limit=500&cursor=${encodeURIComponent(cursor)}` : "?limit=500";
      const page: { items: GuestDto[]; next_cursor: string | null } = await apiRequest(
        `/events/${eventId}/guests${qs}`
      );
      all.push(...page.items);
      cursor = page.next_cursor;
    } while (cursor);
    return all;
  },

  createGuest: (eventId: string, guest: GuestWritePayload) =>
    apiRequest<{ guest: GuestDto; event_version: number; invitation_readiness?: InvitationReadinessDto }>(
      `/events/${eventId}/guests?include_readiness=false`,
      {
        method: "POST",
        body: JSON.stringify(guest),
      }
    ),

  patchGuest: (eventId: string, guestId: string, patch: GuestWritePayload) =>
    apiRequest<{ guest: GuestDto; event_version: number; invitation_readiness?: InvitationReadinessDto }>(
      `/events/${eventId}/guests/${guestId}?include_readiness=false`,
      {
        method: "PATCH",
        body: JSON.stringify(patch),
      }
    ),

  deleteGuest: (eventId: string, guestId: string) =>
    apiRequest<{ deleted: string; event_version: number; invitation_readiness?: InvitationReadinessDto }>(
      `/events/${eventId}/guests/${guestId}?include_readiness=false`,
      {
        method: "DELETE",
      }
    ),

  getGuestReadiness: (eventId: string) =>
    apiRequest<InvitationReadinessDto>(`/events/${eventId}/guests/readiness`),

  setFamilyRepresentative: (eventId: string, familyId: string, guestId: string) =>
    apiRequest<{
      family_id: string;
      representative_guest_id: string;
      event_version: number;
      invitation_readiness: InvitationReadinessDto;
    }>(`/events/${eventId}/families/${encodeURIComponent(familyId)}/representative`, {
      method: "PATCH",
      body: JSON.stringify({ guest_id: guestId }),
    }),

  importGuestsCsv: (eventId: string, csv: string) =>
    apiRequest<{ imported_count: number; event_version: number; invitation_readiness?: InvitationReadinessDto }>(
      `/events/${eventId}/guests/import?include_readiness=false`,
      {
        method: "POST",
        body: JSON.stringify({ csv }),
      }
    ),

  exportGuestsCsv: (eventId: string) =>
    apiRequest<string>(`/events/${eventId}/guests/export`),

  listTables: async (eventId: string): Promise<TableDto[]> => {
    const res = await apiRequest<{ items: TableDto[] }>(`/events/${eventId}/tables`);
    return res.items;
  },

  createTable: (eventId: string, table: Partial<TableDto>) =>
    apiRequest<{ table: TableDto; event_version: number }>(`/events/${eventId}/tables`, {
      method: "POST",
      body: JSON.stringify(table),
    }),

  arrangeTables: (eventId: string, tableIds: string[]) =>
    apiRequest<{ moved: number; event_version: number }>(`/events/${eventId}/tables/arrange`, {
      method: "POST",
      body: JSON.stringify({ table_ids: tableIds }),
    }),

  patchTable: (eventId: string, tableId: string, patch: Partial<TableDto>) =>
    apiRequest<{ table: TableDto; event_version: number }>(`/events/${eventId}/tables/${tableId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  deleteTable: (eventId: string, tableId: string) =>
    apiRequest<{ deleted: string; event_version: number }>(`/events/${eventId}/tables/${tableId}`, {
      method: "DELETE",
    }),

  listRelationships: async (eventId: string): Promise<RelationshipDto[]> => {
    const res = await apiRequest<{ items: RelationshipDto[] }>(`/events/${eventId}/relationships`);
    return res.items;
  },

  createRelationship: (eventId: string, rel: Partial<RelationshipDto>) =>
    apiRequest<{ relationship: RelationshipDto; event_version: number }>(
      `/events/${eventId}/relationships`,
      { method: "POST", body: JSON.stringify(rel) }
    ),

  deleteRelationship: (eventId: string, relId: string) =>
    apiRequest<{ deleted: string; event_version: number }>(
      `/events/${eventId}/relationships/${relId}`,
      { method: "DELETE" }
    ),

  listConstraints: async (eventId: string): Promise<ConstraintDto[]> => {
    const res = await apiRequest<{ items: ConstraintDto[] }>(`/events/${eventId}/constraints`);
    return res.items;
  },

  upsertConstraint: (eventId: string, constraint: Partial<ConstraintDto>) =>
    apiRequest<{ constraint: ConstraintDto; event_version: number }>(
      `/events/${eventId}/constraints`,
      { method: "POST", body: JSON.stringify(constraint) }
    ),

  startOptimization: (
    eventId: string,
    payload: { mode: PlanMode; allow_partial: boolean; time_limit_seconds: number },
    idempotencyKey: string
  ) =>
    apiRequest<{ job: OptimizationJobDto; idempotent_replay: boolean }>(`/events/${eventId}/optimize`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(payload),
    }),

  getJob: (jobId: string) => apiRequest<OptimizationJobDto>(`/jobs/${jobId}`),

  listPlans: async (eventId: string): Promise<SeatingPlanDto[]> => {
    const res = await apiRequest<{ items: SeatingPlanDto[] }>(`/events/${eventId}/plans`);
    return res.items;
  },

  getPlan: (eventId: string, planVersion: number) =>
    apiRequest<SeatingPlanDto>(`/events/${eventId}/plans/${planVersion}`),

  acceptPlan: (eventId: string, planVersion: number) =>
    apiRequest<{ event: EventDto; plan: SeatingPlanDto }>(
      `/events/${eventId}/plans/${planVersion}/accept`,
      { method: "POST" }
    ),

  deleteLatestPlan: (eventId: string) =>
    apiRequest<{
      archived_plan_version: number;
      was_finalized: boolean;
      invitations_previously_sent: number;
      event: EventDto;
    }>(`/events/${eventId}/plans/latest`, { method: "DELETE" }),

  validateMove: (eventId: string, guestId: string, targetTableId: string) =>
    apiRequest<ValidateMoveResponse>(`/events/${eventId}/plans/active/validate-move`, {
      method: "POST",
      body: JSON.stringify({ guest_id: guestId, target_table_id: targetTableId }),
    }),

  executeMove: (eventId: string, guestId: string, targetTableId: string, lockGuest?: boolean) =>
    apiRequest<SeatingPlanDto>(`/events/${eventId}/plans/active/move`, {
      method: "POST",
      body: JSON.stringify({
        guest_id: guestId,
        target_table_id: targetTableId,
        ...(lockGuest !== undefined ? { lock_guest: lockGuest } : {}),
      }),
    }),

  sendInvitations: (
    eventId: string,
    recipients: Array<{ email: string; guest_name: string }>,
    idempotencyKey: string
  ) =>
    apiRequest<{ accepted: number; skipped: number; failed: number; results: EmailDeliveryDto[] }>(
      `/events/${eventId}/invitations/send`,
      {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: JSON.stringify({ recipients }),
      }
    ),

  confirmPlanEmail: (eventId: string, planVersion: number, idempotencyKey: string) =>
    apiRequest<{ email_delivery: EmailDeliveryDto }>(`/events/${eventId}/plans/${planVersion}/confirm-email`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
    }),

  getInvitationTemplate: (eventId: string) =>
    apiRequest<InvitationTemplateStateDto>(`/events/${eventId}/invitations/template`),

  updateInvitationTemplate: (eventId: string, updates: Record<string, unknown>) =>
    apiRequest<InvitationTemplateStateDto>(`/events/${eventId}/invitations/template`, {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),

  uploadCustomTemplate: (
    eventId: string,
    payload: { filename: string; content_type: string; data_base64: string }
  ) =>
    apiRequest<InvitationTemplateStateDto>(`/events/${eventId}/invitations/template/upload`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteCustomTemplate: (eventId: string) =>
    apiRequest<InvitationTemplateStateDto>(`/events/${eventId}/invitations/template/custom`, {
      method: "DELETE",
    }),

  previewInvitation: (eventId: string, targetKey?: string | null) =>
    apiRequest<InvitationPreviewDto>(`/events/${eventId}/invitations/preview`, {
      method: "POST",
      body: JSON.stringify(targetKey ? { target_key: targetKey } : {}),
    }),

  sendTestInvitation: (eventId: string, toEmail: string, targetKey?: string | null) =>
    apiRequest<{ email_delivery: EmailDeliveryDto; preview_target: string; is_finalized: boolean }>(
      `/events/${eventId}/invitations/test-send`,
      {
        method: "POST",
        body: JSON.stringify({ to_email: toEmail, ...(targetKey ? { target_key: targetKey } : {}) }),
      }
    ),

  getInvitationDispatchOverview: (eventId: string) =>
    apiRequest<InvitationDispatchOverviewDto>(`/events/${eventId}/invitations/recipients`),

  dispatchInvitations: (
    eventId: string,
    payload: {
      dispatch_mode: "PENDING_AND_AFFECTED" | "PENDING_ONLY" | "AFFECTED_ONLY" | "RETRY_FAILED";
      confirm_dispatch: boolean;
      target_keys?: string[];
    },
    idempotencyKey: string
  ) =>
    apiRequest<{
      plan_version: number;
      dispatch_mode: string;
      accepted: number;
      skipped: number;
      failed: number;
      results: Array<Record<string, unknown>>;
      overview: InvitationDispatchOverviewDto;
    }>(`/events/${eventId}/invitations/send`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(payload),
    }),

  retryFailedInvitations: (eventId: string, idempotencyKey: string) =>
    apiRequest<{
      plan_version: number;
      accepted: number;
      skipped: number;
      failed: number;
      overview: InvitationDispatchOverviewDto;
    }>(`/events/${eventId}/invitations/retry`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify({}),
    }),
};
