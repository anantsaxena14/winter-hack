import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { seatingApi } from "@/services/api";
import type { GuestDto, GuestWritePayload, JobStatus, PlanMode, RelationshipDto, TableDto } from "@/types/api";

const ACTIVE_JOB_STATUSES = new Set<JobStatus>([
  "QUEUED",
  "VALIDATING",
  "PRECHECK",
  "SOLVING",
  "VERIFYING",
]);

export function useEvents(enabled = true) {
  return useQuery({
    queryKey: ["events"],
    queryFn: seatingApi.listEvents,
    enabled,
  });
}

export function useEventSummary(eventId: string | null) {
  return useQuery({
    queryKey: ["event-summary", eventId],
    queryFn: () => seatingApi.getEventSummary(eventId!),
    enabled: Boolean(eventId),
  });
}

export function useGuests(eventId: string | null) {
  return useQuery({
    queryKey: ["guests", eventId],
    queryFn: () => seatingApi.listAllGuests(eventId!),
    enabled: Boolean(eventId),
  });
}

export function useGuestReadiness(eventId: string | null) {
  return useQuery({
    queryKey: ["guest-readiness", eventId],
    queryFn: () => seatingApi.getGuestReadiness(eventId!),
    enabled: Boolean(eventId),
  });
}

export function useTables(eventId: string | null) {
  return useQuery({
    queryKey: ["tables", eventId],
    queryFn: () => seatingApi.listTables(eventId!),
    enabled: Boolean(eventId),
  });
}

export function useRelationships(eventId: string | null) {
  return useQuery({
    queryKey: ["relationships", eventId],
    queryFn: () => seatingApi.listRelationships(eventId!),
    enabled: Boolean(eventId),
  });
}

export function usePlans(eventId: string | null) {
  return useQuery({
    queryKey: ["plans", eventId],
    queryFn: () => seatingApi.listPlans(eventId!),
    enabled: Boolean(eventId),
  });
}

export function useOptimizationJob(jobId: string | null) {
  return useQuery({
    queryKey: ["job", jobId],
    queryFn: () => seatingApi.getJob(jobId!),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status && !ACTIVE_JOB_STATUSES.has(status)) return false;
      if (query.state.data?.mode !== "INCREMENTAL") return 700;
      return query.state.dataUpdateCount < 5 ? 200 : 900;
    },
  });
}

type Resource = "guests" | "guest-readiness" | "tables" | "relationships" | "plans";

export function useInvalidateEvent(eventId: string | null, ...resources: Resource[]) {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["events"] });
    if (eventId) {
      qc.invalidateQueries({ queryKey: ["event-summary", eventId] });
      for (const resource of resources) {
        qc.invalidateQueries({ queryKey: [resource, eventId] });
      }
    }
  };
}

export function useStartOptimization(eventId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (opts: { mode: PlanMode; allow_partial: boolean; time_limit_seconds: number }) => {
      const idempKey = `opt-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      return seatingApi.startOptimization(eventId!, opts, idempKey);
    },
    onSuccess: ({ job }) => {
      qc.setQueryData(["job", job.job_id], job);
    },
  });
}

export function useAcceptPlan(eventId: string | null) {
  const invalidate = useInvalidateEvent(eventId, "plans", "guests");
  return useMutation({
    mutationFn: (planVersion: number) => seatingApi.acceptPlan(eventId!, planVersion),
    onSuccess: invalidate,
  });
}

export function useDeleteLatestPlan(eventId: string | null) {
  const invalidate = useInvalidateEvent(eventId, "plans", "guests");
  return useMutation({
    mutationFn: () => seatingApi.deleteLatestPlan(eventId!),
    onSuccess: invalidate,
  });
}

export function useGuestMutations(eventId: string | null) {
  const qc = useQueryClient();
  const key = ["guests", eventId];
  const invalidateGuests = useInvalidateEvent(eventId, "guests");
  const invalidate = useInvalidateEvent(eventId, "guests", "guest-readiness", "relationships");
  return {
    createGuest: useMutation({
      mutationFn: (guest: GuestWritePayload) => seatingApi.createGuest(eventId!, guest),
      onSuccess: invalidate,
    }),
    patchGuest: useMutation({
      mutationFn: ({ guestId, patch }: { guestId: string; patch: GuestWritePayload }) =>
        seatingApi.patchGuest(eventId!, guestId, patch),
      onMutate: async ({ guestId, patch }) => {
        await qc.cancelQueries({ queryKey: key });
        const previous = qc.getQueryData<GuestDto[]>(key)?.find(g => g.guest_id === guestId);
        qc.setQueryData<GuestDto[]>(key, list =>
          list?.map(g => g.guest_id === guestId ? { ...g, ...patch } : g));
        return { previous };
      },
      onError: (_, { guestId }, context) => {
        const previous = context?.previous;
        if (previous) qc.setQueryData<GuestDto[]>(key, list =>
          list?.map(g => g.guest_id === guestId ? previous : g));
      },
      onSettled: invalidate,
    }),
    deleteGuest: useMutation({
      mutationFn: (guestId: string) => seatingApi.deleteGuest(eventId!, guestId),
      onSuccess: invalidate,
    }),
    setFamilyRepresentative: useMutation({
      mutationFn: ({ familyId, guestId }: { familyId: string; guestId: string }) =>
        seatingApi.setFamilyRepresentative(eventId!, familyId, guestId),
      onSuccess: async ({ invitation_readiness }) => {
        const readinessKey = ["guest-readiness", eventId];
        await qc.cancelQueries({ queryKey: readinessKey });
        qc.setQueryData(readinessKey, invitation_readiness);
        invalidateGuests();
      },
    }),
    importCsv: useMutation({
      mutationFn: (csv: string) => seatingApi.importGuestsCsv(eventId!, csv),
      onSuccess: invalidate,
    }),
  };
}

export function useTableMutations(eventId: string | null) {
  const invalidate = useInvalidateEvent(eventId, "tables");
  return {
    createTable: useMutation({
      mutationFn: (table: Partial<TableDto>) => seatingApi.createTable(eventId!, table),
      onSuccess: invalidate,
    }),
    patchTable: useMutation({
      mutationFn: ({ tableId, patch }: { tableId: string; patch: Partial<TableDto> }) =>
        seatingApi.patchTable(eventId!, tableId, patch),
      onSuccess: invalidate,
    }),
    deleteTable: useMutation({
      mutationFn: (tableId: string) => seatingApi.deleteTable(eventId!, tableId),
      onSuccess: invalidate,
    }),
  };
}

export function useRelationshipMutations(eventId: string | null) {
  const invalidate = useInvalidateEvent(eventId, "relationships");
  return {
    createRelationship: useMutation({
      mutationFn: (rel: Partial<RelationshipDto>) => seatingApi.createRelationship(eventId!, rel),
      onSuccess: invalidate,
    }),
    deleteRelationship: useMutation({
      mutationFn: (relId: string) => seatingApi.deleteRelationship(eventId!, relId),
      onSuccess: invalidate,
    }),
  };
}
