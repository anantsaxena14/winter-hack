export type AppRoute =
  | "auth"
  | "reset-password"
  | "events"
  | "dashboard"
  | "guests"
  | "tables"
  | "constraints"
  | "planner"
  | "results"
  | "invitations"
  | "history"
  | "settings";

export type RsvpStatus = "CONFIRMED" | "PENDING" | "CANCELLED";

export type SolverStage =
  | "QUEUED"
  | "VALIDATING"
  | "PRECHECK"
  | "SOLVING"
  | "VERIFYING"
  | "SUCCEEDED";

export interface PreviewEvent {
  id: string;
  name: string;
  date: string;
  venue: string;
  totalGuests: number;
  confirmedGuests: number;
  pendingGuests: number;
  cancelledGuests: number;
  totalTables: number;
  availableSeats: number;
  assignedGuests: number;
  unassignedGuests: number;
  satisfactionScore: number;
  mandatoryViolations: number;
  optimizationStatus: "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "RUNNING";
  activePlanVersion: number;
}

export interface PreviewGuest {
  id: string;
  name: string;
  familyGroup: string;
  rsvpStatus: RsvpStatus;
  ageCategory: "ELDER" | "ADULT" | "CHILD";
  isElderly: boolean;
  requiresWheelchair: boolean;
  isVip: boolean;
  preferredZone: string;
  assignedTableId: string | null;
  isLocked: boolean;
  dietary?: string;
}

export interface PreviewTable {
  id: string;
  name: string;
  capacity: number;
  wheelchairCapacity: number;
  zone: string;
  warmthRating: number;
  draughtExposure: "LOW" | "MODERATE" | "HIGH";
  nearEntrance: boolean;
  nearStage: boolean;
  isVipOnly: boolean;
  isAvailable: boolean;
  x: number;
  y: number;
  assignedGuestIds: string[];
  hasWarning?: string;
}

export interface PreviewConstraint {
  id: string;
  title: string;
  category: "MANDATORY" | "PREFERENCE";
  type: string;
  weight?: number;
  description: string;
  satisfied: boolean;
}

export interface PreviewPlanVersion {
  version: number;
  createdAt: string;
  mode: "INITIAL" | "INCREMENTAL" | "FULL";
  solverStatus: "OPTIMAL" | "FEASIBLE";
  satisfactionScore: number;
  preservedPct: number;
  movedGuests: number;
  newlyAssigned: number;
  removedGuests: number;
  executionMs: number;
  isActive: boolean;
  summary: string;
}
