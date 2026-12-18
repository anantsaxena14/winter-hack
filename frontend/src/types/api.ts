export type RsvpStatus = "CONFIRMED" | "PENDING" | "CANCELLED";
export type AgeCategory = "ELDER" | "ADULT" | "CHILD";
export type DraughtExposure = "LOW" | "MODERATE" | "HIGH";
export type RelationType = "MUST_SIT_TOGETHER" | "MUST_SEPARATE" | "PREFER_TOGETHER";
export type PlanMode = "INITIAL" | "INCREMENTAL" | "FULL" | "PARTIAL";
export type SolverStatus = "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "UNKNOWN" | "MODEL_INVALID";
export type JobStatus =
  | "QUEUED"
  | "VALIDATING"
  | "PRECHECK"
  | "SOLVING"
  | "VERIFYING"
  | "SUCCEEDED"
  | "INFEASIBLE"
  | "STALE"
  | "FAILED";

export interface SolverWeightsDto {
  family_cohesion: number;
  friend_together: number;
  elder_warmth: number;
  vip_preference: number;
  preferred_zone: number;
  preferred_table: number;
  balanced_occupancy: number;
  disruption_minimization: number;
}

export interface EventDto {
  event_id: string;
  organizer_id: string;
  name: string;
  event_date: string;
  venue: string;
  target_capacity: number;
  event_version: number;
  accepted_plan_version: number | null;
  finalized_seating_fingerprint?: string | null;
  invitations_sent_count?: number;
  zones: string[];
  weights: SolverWeightsDto;
  created_at: string;
  updated_at: string;
}

export interface GuestDto {
  guest_id: string;
  name: string;
  email: string | null;
  family_id: string | null;
  invite_individually: boolean;
  is_family_representative: boolean;
  rsvp_status: RsvpStatus;
  age_category: AgeCategory;
  is_elderly: boolean;
  requires_wheelchair: boolean;
  is_vip: boolean;
  mandatory_warmth: boolean;
  mandatory_group_id: string | null;
  preferred_zone: string | null;
  preferred_table_id: string | null;
  prefer_with_guest_ids: string[];
  avoid_guest_ids: string[];
  dietary: string | null;
  notes: string | null;
  assigned_table_id: string | null;
  is_locked: boolean;
}

export type GuestWritePayload = Partial<GuestDto> & {
  enforce_email_validation?: boolean;
  save_as_draft?: boolean;
};

export interface BlockingGuestDto {
  guest_id: string;
  name: string;
  family_id: string | null;
  reason: string;
}

export interface FamilyIssueDto {
  family_id: string;
  reason: string;
  member_ids: string[];
}

export interface FamilyInvitationSummaryDto {
  family_id: string;
  total_active: number;
  individual_count: number;
  combined_count: number;
  representative_guest_id: string | null;
  representative_name: string | null;
  representative_email: string | null;
  mode: "ALL_INDIVIDUAL" | "SINGLE_MEMBER" | "COMBINED_ONLY" | "MIXED";
  valid: boolean;
  status_reason: string;
  member_ids: string[];
}

export interface DuplicateEmailWarningDto {
  email: string;
  guest_ids: string[];
  guest_names: string[];
  message: string;
}

export interface InvitationReadinessDto {
  ready: boolean;
  draft_count: number;
  blocking_guest_ids: string[];
  blocking_guests: BlockingGuestDto[];
  family_issues: FamilyIssueDto[];
  families: FamilyInvitationSummaryDto[];
  duplicate_email_warnings: DuplicateEmailWarningDto[];
}

export interface TableDto {
  table_id: string;
  name: string;
  capacity: number;
  wheelchair_capacity: number;
  zone: string;
  warmth_rating: number;
  draught_exposure: DraughtExposure;
  near_entrance: boolean;
  near_stage: boolean;
  is_accessible: boolean;
  is_vip_only: boolean;
  allowed_group_ids: string[];
  creation_order?: number | null;
  grid_order?: number | null;
  x: number;
  y: number;
  is_available: boolean;
}

export interface RelationshipDto {
  rel_id: string;
  guest_a_id: string;
  guest_b_id: string;
  relation_type: RelationType;
  is_mandatory: boolean;
  weight: number;
}

export interface ConstraintDto {
  constraint_id: string;
  scope: string;
  rule_type: string;
  is_mandatory: boolean;
  weight: number;
  params: Record<string, unknown>;
}

export interface DisruptionMetricsDto {
  newly_assigned: number;
  removed_guests: number;
  moved_guests: number;
  preserved_guests: number;
  preserved_pct: number;
  affected_table_ids: string[];
}

export interface SeatingPlanDto {
  plan_version: number;
  base_event_version: number;
  mode: PlanMode;
  status: string;
  solver_status: SolverStatus;
  satisfaction_score: number;
  satisfaction_before?: number | null;
  reoptimization_tier?: string | null;
  change_summary?: string | null;
  mandatory_violations: number;
  objective_value: number | null;
  objective_bound: number | null;
  execution_ms: number;
  assignments: Record<string, string>;
  unassigned_guests: Record<string, string>;
  disruption_metrics: DisruptionMetricsDto;
  diagnostics: string[];
  suggested_resolutions: string[];
  created_at: string;
}

export type SeatingLifecycleState =
  | "NO_PLAN"
  | "DRAFT"
  | "FINALIZED_LOCKED"
  | "FINALIZED_CHANGES_PENDING";

export interface SeatingLifecycleDto {
  state: SeatingLifecycleState;
  can_generate_plan: boolean;
  requires_reoptimization: boolean;
  recommended_mode: PlanMode;
  accepted_plan_version: number | null;
  latest_plan_version: number | null;
  seating_changed: boolean;
  message: string;
}

export interface EventSummaryDto {
  event: EventDto;
  metrics: {
    total_guests: number;
    confirmed_guests: number;
    pending_rsvps: number;
    cancelled_guests: number;
    total_tables: number;
    available_seats: number;
    assigned_guests: number;
    unassigned_guests: number;
    satisfaction_score: number;
    mandatory_violations: number;
    optimization_status: string;
  };
  active_plan: SeatingPlanDto | null;
  latest_plan_version?: number | null;
  latest_plan_status?: string | null;
  invitations_sent_count?: number;
  seating_lifecycle?: SeatingLifecycleDto;
}

export interface OptimizationJobDto {
  job_id: string;
  event_id: string;
  organizer_id: string;
  snapshot_event_version: number;
  mode: PlanMode;
  status: JobStatus;
  stage_message: string;
  resulting_plan_version: number | null;
  error_message: string | null;
  diagnostics: string[];
  created_at: string;
  updated_at: string;
}

export interface ValidateMoveResponse {
  valid: boolean;
  violations: string[];
  satisfaction_score?: number;
}

export interface EmailDeliveryDto {
  status: "ACCEPTED_BY_SES" | "SKIPPED_DUPLICATE" | "RATE_LIMITED" | "DISABLED" | "FAILED";
  template_name: string;
  ses_message_id: string | null;
  note: string;
}

export interface AuthMeDto {
  firebase_uid: string;
  email: string;
  display_name: string;
  photo_url?: string | null;
  email_verified: boolean;
  auth_providers: string[];
  onboarding_completed: boolean;
  needs_password_setup: boolean;
  eligible: boolean;
  blocked_reason?: string;
}

export interface OnboardingCompleteResponse {
  profile: {
    organizer_id: string;
    email: string;
    display_name: string;
    photo_url?: string | null;
    auth_providers: string[];
    onboarding_completed: boolean;
  };
  welcome_email: EmailDeliveryDto;
}

export interface InvitationTemplateConfigDto {
  mode: "DEFAULT" | "CUSTOM";
  event_time: string;
  venue_address: string;
  custom_message: string;
  arrival_instructions: string;
  rsvp_instructions: string;
  custom_template_key: string | null;
  custom_template_filename: string | null;
  custom_template_content_type: string | null;
  custom_template_size_bytes: number | null;
  updated_at?: string | null;
}

export interface InvitationTemplateStateDto {
  event_id: string;
  event_version: number;
  invitation_config: InvitationTemplateConfigDto;
  has_custom_template: boolean;
  supported_formats: string[];
  max_size_bytes: number;
}

export interface InvitationTargetSummaryDto {
  target_key: string;
  kind: "INDIVIDUAL" | "FAMILY";
  recipient_label: string;
  recipient_email: string | null;
  covered_count: number;
}

export interface InvitationPreviewDto {
  event_id: string;
  is_finalized: boolean;
  plan_version: number | null;
  mode: "DEFAULT" | "CUSTOM";
  selected_target: {
    target_key: string;
    kind: "INDIVIDUAL" | "FAMILY";
    recipient_label: string;
    recipient_email: string | null;
    covered_guest_ids: string[];
    rsvp_summary: string;
    seating_rows: Array<{
      guest_id: string;
      guest_name: string;
      table_name: string;
      zone: string;
      arrival_hint?: string;
    }>;
  };
  available_targets: InvitationTargetSummaryDto[];
  subject: string;
  html_body: string;
  text_body: string;
  custom_asset: {
    filename: string | null;
    content_type: string | null;
    data_url: string;
  } | null;
  warnings: string[];
}

export type DispatchState =
  | "PENDING"
  | "UPDATE_NEEDED"
  | "SENT_CURRENT"
  | "UNCHANGED_ALREADY_SENT"
  | "FAILED";

export interface InvitationRecordDto {
  event_id: string;
  plan_version: number;
  target_key: string;
  kind: "INDIVIDUAL" | "FAMILY";
  recipient_label: string;
  recipient_email: string;
  representative_guest_id: string | null;
  family_id: string | null;
  covered_guest_ids: string[];
  seating_rows: Array<{
    guest_id: string;
    guest_name: string;
    table_name: string;
    zone: string;
  }>;
  template_mode: "DEFAULT" | "CUSTOM";
  status: string;
  ses_message_id: string | null;
  status_note: string;
  send_attempts: number;
  is_seating_update: boolean;
  sent_at: string;
  updated_at: string;
}

export interface InvitationRecipientDto {
  target_key: string;
  kind: "INDIVIDUAL" | "FAMILY";
  recipient_label: string;
  recipient_email: string | null;
  representative_guest_id: string | null;
  family_id: string | null;
  covered_guest_ids: string[];
  rsvp_summary: string;
  seating_rows: Array<{
    guest_id: string;
    guest_name: string;
    table_id: string | null;
    table_name: string;
    zone: string;
  }>;
  previous_seating_rows: Array<{
    guest_id: string;
    guest_name: string;
    table_name: string;
    zone: string;
  }>;
  dispatch_state: DispatchState;
  last_record: InvitationRecordDto | null;
}

export interface InvitationDispatchOverviewDto {
  event_id: string;
  is_finalized: boolean;
  is_demo: boolean;
  finalized_plan_version: number | null;
  readiness: InvitationReadinessDto;
  can_dispatch: boolean;
  block_reason: string | null;
  stats: {
    total_guests_covered: number;
    individual_invitations: number;
    family_invitations: number;
    pending_invitations: number;
    affected_updates: number;
    accepted_by_ses: number;
    failed_invitations: number;
    confirmed_deliveries: number;
  };
  recipients: InvitationRecipientDto[];
  history: InvitationRecordDto[];
}
