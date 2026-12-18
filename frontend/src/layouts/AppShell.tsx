import { useState, type ReactNode } from "react";
import {
  CalendarHeart,
  CheckCircle2,
  GitCompareArrows,
  LayoutDashboard,
  LayoutGrid,
  LogIn,
  Mail,
  Menu,
  Play,
  Settings,
  ShieldCheck,
  Sparkles,
  UserCircle2,
  Users,
  X,
} from "lucide-react";
import { Badge, Button } from "@/components/Primitives";
import { isFirebaseConfigured, type AuthSession } from "@/services/auth";
import type { EventDto, SeatingLifecycleDto } from "@/types/api";
import type { AppRoute } from "@/types/ui";

interface NavItem {
  id: AppRoute;
  label: string;
  icon: ReactNode;
  group: "workspace" | "planning" | "account";
}

function getNavItems(isLoggedIn: boolean): NavItem[] {
  return [
    { id: "dashboard", label: "Dashboard", icon: <LayoutDashboard className="w-4 h-4" />, group: "workspace" },
    { id: "guests", label: "Guests", icon: <Users className="w-4 h-4" />, group: "workspace" },
    { id: "tables", label: "Tables & Venue", icon: <LayoutGrid className="w-4 h-4" />, group: "workspace" },
    { id: "constraints", label: "Constraints", icon: <ShieldCheck className="w-4 h-4" />, group: "workspace" },
    { id: "planner", label: "Seating Planner", icon: <Sparkles className="w-4 h-4" />, group: "planning" },
    { id: "results", label: "Optimization Results", icon: <CheckCircle2 className="w-4 h-4" />, group: "planning" },
    { id: "invitations", label: "Invitations", icon: <Mail className="w-4 h-4" />, group: "planning" },
    { id: "history", label: "History & Diffs", icon: <GitCompareArrows className="w-4 h-4" />, group: "planning" },
    { id: "events", label: "Events", icon: <CalendarHeart className="w-4 h-4" />, group: "account" },
    { id: "settings", label: "Event Settings", icon: <Settings className="w-4 h-4" />, group: "account" },
    {
      id: "auth",
      label: isLoggedIn ? "Profile" : "Organizer Sign In",
      icon: isLoggedIn ? <UserCircle2 className="w-4 h-4" /> : <LogIn className="w-4 h-4" />,
      group: "account",
    },
  ];
}

interface AppShellProps {
  activeRoute: AppRoute;
  onNavigate: (route: AppRoute) => void;
  events: EventDto[];
  activeEventId: string | null;
  onSelectEvent: (eventId: string) => void;
  seatingLifecycle?: SeatingLifecycleDto;
  onGeneratePlan: () => void;
  isOptimizing: boolean;
  session: AuthSession | null;
  children: ReactNode;
}

export function AppShell({
  activeRoute,
  onNavigate,
  events,
  activeEventId,
  onSelectEvent,
  seatingLifecycle,
  onGeneratePlan,
  isOptimizing,
  session,
  children,
}: AppShellProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const isLoggedIn = Boolean(session && session.onboardingCompleted && !session.needsPasswordSetup);
  const navItems = getNavItems(isLoggedIn);

  const renderNavGroup = (group: NavItem["group"], heading: string) => (
    <div key={group} className="space-y-1">
      <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-[var(--color-text-muted)]">
        {heading}
      </p>
      {navItems.filter((item) => item.group === group).map((item) => {
        const active = activeRoute === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => {
              onNavigate(item.id);
              setMobileMenuOpen(false);
            }}
            className={`w-full flex items-center gap-2.5 px-3 py-2 text-sm rounded-[var(--radius-sm)] transition-colors duration-150 cursor-pointer text-left ${
              active
                ? "bg-[var(--color-surface-sage)] text-[var(--color-sage-strong)] font-semibold border border-[var(--color-sage-soft)]"
                : "text-[var(--color-text-secondary)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-text-primary)] border border-transparent"
            }`}
          >
            {item.icon}
            <span className="truncate">{item.label}</span>
          </button>
        );
      })}
    </div>
  );

  const sidebarContent = (
    <div className="flex flex-col min-h-full justify-between gap-4 p-4">
      <div className="space-y-5">
        <div className="px-2 pt-1">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-[var(--radius-sm)] bg-[var(--color-sage-strong)] text-white flex items-center justify-center font-editorial text-base font-semibold shrink-0">
              S
            </div>
            <div className="min-w-0">
              <p className="font-editorial text-base font-semibold leading-tight text-[var(--color-text-primary)] truncate">
                Shaadi Seating
              </p>
              <p className="text-[11px] text-[var(--color-text-muted)]">OR-Tools CP-SAT</p>
            </div>
          </div>
        </div>

        <nav className="space-y-4" aria-label="Primary navigation">
          {renderNavGroup("workspace", "Event Setup")}
          {renderNavGroup("planning", "Seating & Solver")}
          {renderNavGroup("account", "Account & Admin")}
        </nav>
      </div>

      <button
        type="button"
        onClick={() => {
          onNavigate("auth");
          setMobileMenuOpen(false);
        }}
        className="pt-4 border-t border-[var(--color-border)] px-2 space-y-1.5 w-full text-left hover:opacity-90 cursor-pointer"
      >
        <Badge tone={isFirebaseConfigured() ? "success" : "sage"} className="w-full justify-center">
          {isFirebaseConfigured() ? "Firebase Auth" : "Local Dev API"}
        </Badge>
        <p className="text-xs font-medium text-[var(--color-text-primary)] text-center truncate">
          {session?.displayName || "Profile"}
        </p>
        <p className="text-[11px] text-[var(--color-text-muted)] text-center truncate">
          {session?.email || ""}
        </p>
      </button>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[var(--color-canvas)] text-[var(--color-text-primary)] overflow-x-clip">
      {isLoggedIn ? (
        <aside className="hidden md:block w-60 lg:w-64 shrink-0 border-r border-[var(--color-border)] bg-[var(--color-surface)]">
          <div className="sticky top-0 h-screen overflow-y-auto">{sidebarContent}</div>
        </aside>
      ) : null}

      {isLoggedIn && mobileMenuOpen ? (
        <div className="fixed inset-0 z-40 md:hidden flex">
          <div
            className="fixed inset-0 bg-[#29352D]/35"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-64 max-w-[85vw] bg-[var(--color-surface)] border-r border-[var(--color-border)] h-full overflow-y-auto">
            <div className="flex justify-end p-2">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
                className="p-2 rounded-[var(--radius-sm)] text-[var(--color-text-secondary)] hover:bg-[var(--color-surface-muted)]"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            {sidebarContent}
          </aside>
        </div>
      ) : null}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 bg-[var(--color-surface)]/95 backdrop-blur-xs border-b border-[var(--color-border)] px-3 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-2 sm:gap-3">
          {isLoggedIn ? (
            <>
              <div className="flex items-center gap-2 sm:gap-3 min-w-0 flex-1">
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(true)}
                  aria-label="Open navigation menu"
                  className="md:hidden shrink-0 p-2 rounded-[var(--radius-sm)] border border-[var(--color-border)] text-[var(--color-text-primary)] hover:bg-[var(--color-surface-muted)] cursor-pointer"
                >
                  <Menu className="w-4 h-4" />
                </button>

                <label className="sr-only" htmlFor="active-event-select">
                  Select active wedding event
                </label>
                <select
                  id="active-event-select"
                  value={activeEventId || ""}
                  onChange={(e) => onSelectEvent(e.target.value)}
                  disabled={events.length === 0}
                  className="h-9 w-full max-w-[175px] sm:max-w-xs truncate rounded-[var(--radius-sm)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] px-2.5 sm:px-3 text-xs sm:text-sm font-medium text-[var(--color-text-primary)]"
                >
                  {events.length === 0 ? (
                    <option value="">No events yet</option>
                  ) : (
                    events.map((ev) => (
                      <option key={ev.event_id} value={ev.event_id}>
                        {ev.name}
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {seatingLifecycle?.state === "FINALIZED_LOCKED" ? (
                  <Badge tone="success" icon={<CheckCircle2 className="w-3.5 h-3.5" />}>
                    <span className="hidden sm:inline">
                      Finalized · Plan v{seatingLifecycle.accepted_plan_version}
                    </span>
                    <span className="sm:hidden">v{seatingLifecycle.accepted_plan_version}</span>
                  </Badge>
                ) : (
                  <Button
                    variant="primary"
                    size="md"
                    icon={<Play className="w-3.5 h-3.5" />}
                    loading={isOptimizing}
                    loadingText="Generating plan..."
                    onClick={onGeneratePlan}
                    disabled={!activeEventId}
                  >
                    <span className="hidden sm:inline">
                      {seatingLifecycle?.state === "FINALIZED_CHANGES_PENDING"
                        ? "Update Seating Plan"
                        : "Generate Seating Plan"}
                    </span>
                    <span className="sm:hidden">
                      {seatingLifecycle?.state === "FINALIZED_CHANGES_PENDING" ? "Reoptimize" : "Optimize"}
                    </span>
                  </Button>
                )}
              </div>
            </>
          ) : (
            <div className="max-w-5xl w-full mx-auto flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="w-8 h-8 rounded-[var(--radius-sm)] bg-[var(--color-sage-strong)] text-white flex items-center justify-center font-editorial text-base font-semibold shrink-0">
                  S
                </div>
                <div className="min-w-0">
                  <p className="font-editorial text-base font-semibold leading-tight text-[var(--color-text-primary)] truncate">
                    Shaadi Seating Solver
                  </p>
                  <p className="text-[11px] text-[var(--color-text-muted)] hidden sm:block">
                    Constraint-aware winter wedding seating optimization
                  </p>
                </div>
              </div>
              <Badge tone={isFirebaseConfigured() ? "success" : "sage"} className="shrink-0">
                {isFirebaseConfigured() ? "Firebase Auth" : "Local Dev API"}
              </Badge>
            </div>
          )}
        </header>

        <main
          className={
            isLoggedIn
              ? "flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto min-w-0"
              : "flex-1 flex items-center justify-center p-4 sm:p-6 lg:p-8 w-full min-w-0"
          }
        >
          {children}
        </main>
      </div>
    </div>
  );
}
