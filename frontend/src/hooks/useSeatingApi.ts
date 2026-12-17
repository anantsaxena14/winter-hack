import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { seatingApi } from "@/services/api";
import type { GuestDto, JobStatus, PlanMode, RelationshipDto, TableDto } from "@/types/api";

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
      return !status || ACTIVE_JOB_STATUSES.has(status) ? 700 : false;
    },
  });
}

export function useInvalidateEvent(eventId: string | null) {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["events"] });
    if (eventId) {
      qc.invalidateQueries({ queryKey: ["event-summary", eventId] });
      qc.invalidateQueries({ queryKey: ["guests", eventId] });
      qc.invalidateQueries({ queryKey: ["tables", eventId] });
      qc.invalidateQueries({ queryKey: ["relationships", eventId] });
      qc.invalidateQueries({ queryKey: ["plans", eventId] });
    }
  };
}

export function useStartOptimization(eventId: string | null) {
  const invalidate = useInvalidateEvent(eventId);
  return useMutation({
    mutationFn: (opts: { mode: PlanMode; allow_partial: boolean; time_limit_seconds: number }) => {
      const idempKey = `opt-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      return seatingApi.startOptimization(eventId!, opts, idempKey);
    },
    onSuccess: invalidate,
  });
}

export function useAcceptPlan(eventId: string | null) {
  const invalidate = useInvalidateEvent(eventId);
  return useMutation({
    mutationFn: (planVersion: number) => seatingApi.acceptPlan(eventId!, planVersion),
    onSuccess: invalidate,
  });
}

export function useGuestMutations(eventId: string | null) {
  const invalidate = useInvalidateEvent(eventId);
  return {
    createGuest: useMutation({
      mutationFn: (guest: Partial<GuestDto>) => seatingApi.createGuest(eventId!, guest),
      onSuccess: invalidate,
    }),
    patchGuest: useMutation({
      mutationFn: ({ guestId, patch }: { guestId: string; patch: Partial<GuestDto> }) =>
        seatingApi.patchGuest(eventId!, guestId, patch),
      onSuccess: invalidate,
    }),
    deleteGuest: useMutation({
      mutationFn: (guestId: string) => seatingApi.deleteGuest(eventId!, guestId),
      onSuccess: invalidate,
    }),
    importCsv: useMutation({
      mutationFn: (csv: string) => seatingApi.importGuestsCsv(eventId!, csv),
      onSuccess: invalidate,
    }),
  };
}

export function useTableMutations(eventId: string | null) {
  const invalidate = useInvalidateEvent(eventId);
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
  const invalidate = useInvalidateEvent(eventId);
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
