import type { GuestDto, RsvpStatus } from "@/types/api";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function isValidEmailAddress(value: string | null | undefined): boolean {
  if (!value) return false;
  const clean = value.trim();
  return clean.length > 0 && EMAIL_RE.test(clean);
}

export interface GuestEmailRequirementResult {
  required: boolean;
  reason: string;
  sharedWithNames: string[];
}

export function evaluateGuestEmailRequirementClient(
  candidate: {
    guestId?: string | null;
    email?: string | null;
    familyId?: string | null;
    inviteIndividually: boolean;
    isFamilyRepresentative: boolean;
    rsvpStatus: RsvpStatus;
  },
  allGuests: GuestDto[]
): GuestEmailRequirementResult {
  const cleanEmail = (candidate.email || "").trim().toLowerCase();
  const sharedWithNames = cleanEmail
    ? allGuests
        .filter(
          (g) =>
            g.guest_id !== candidate.guestId &&
            g.rsvp_status !== "CANCELLED" &&
            (g.email || "").trim().toLowerCase() === cleanEmail
        )
        .map((g) => g.name)
    : [];

  if (candidate.rsvpStatus === "CANCELLED") {
    return {
      required: false,
      reason: "Cancelled guests do not require an invitation email.",
      sharedWithNames,
    };
  }

  const fam = (candidate.familyId || "").trim();
  const activeFamOthers = fam
    ? allGuests.filter(
        (g) =>
          g.guest_id !== candidate.guestId &&
          g.rsvp_status !== "CANCELLED" &&
          (g.family_id || "").trim() === fam
      )
    : [];

  if (candidate.inviteIndividually) {
    return {
      required: true,
      reason: "Invite Individually is selected, so this guest must have their own email address.",
      sharedWithNames,
    };
  }

  if (!fam) {
    return {
      required: true,
      reason: "Guest is independent (no family/group), so an email address is required.",
      sharedWithNames,
    };
  }

  if (activeFamOthers.length === 0) {
    return {
      required: true,
      reason: `Guest is currently the only active member in family '${fam}', so an email address is required.`,
      sharedWithNames,
    };
  }

  const eligibleOthers = activeFamOthers.filter(
    (m) => !m.invite_individually && isValidEmailAddress(m.email)
  );
  const preferredRep =
    eligibleOthers.find((m) => m.is_family_representative) ?? eligibleOthers[0] ?? null;

  if (candidate.isFamilyRepresentative) {
    return {
      required: true,
      reason: `Designated as the representative for '${fam}', so a valid email address is required.`,
      sharedWithNames,
    };
  }

  if (preferredRep) {
    return {
      required: false,
      reason: `Optional — covered by combined family invitation to ${preferredRep.name} (${preferredRep.email}).`,
      sharedWithNames,
    };
  }

  return {
    required: true,
    reason: `Family '${fam}' does not yet have another eligible representative with a valid email address.`,
    sharedWithNames,
  };
}
