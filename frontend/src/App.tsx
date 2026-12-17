import { lazy, Suspense, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AnimatePresence, motion, MotionConfig } from "motion/react";
import {
  useAcceptPlan,
  useEvents,
  useEventSummary,
  useInvalidateEvent,
  useOptimizationJob,
  usePlans,
  useStartOptimization,
} from "@/hooks/useSeatingApi";
import { AppShell } from "@/layouts/AppShell";
import { AuthPage } from "@/pages/AuthPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { getSavedSession, subscribeToAuthSession, type AuthSession } from "@/services/auth";
import type { PlanMode } from "@/types/api";
import type { AppRoute } from "@/types/ui";

const ConstraintsPage = lazy(() => import("@/pages/ConstraintsPage").then(m => ({ default: m.ConstraintsPage })));
const EventsPage = lazy(() => import("@/pages/EventsPage").then(m => ({ default: m.EventsPage })));
const GuestsPage = lazy(() => import("@/pages/GuestsPage").then(m => ({ default: m.GuestsPage })));
const HistoryPage = lazy(() => import("@/pages/HistoryPage").then(m => ({ default: m.HistoryPage })));
const PlannerPage = lazy(() => import("@/pages/PlannerPage").then(m => ({ default: m.PlannerPage })));
const ResultsPage = lazy(() => import("@/pages/ResultsPage").then(m => ({ default: m.ResultsPage })));
const SettingsPage = lazy(() => import("@/pages/SettingsPage").then(m => ({ default: m.SettingsPage })));
const TablesPage = lazy(() => import("@/pages/TablesPage").then(m => ({ default: m.TablesPage })));
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 5_000,
    },
  },
});

const VALID_ROUTES: AppRoute[] = [
  "auth",
  "reset-password",
  "events",
  "dashboard",
  "guests",
  "tables",
  "constraints",
  "planner",
  "results",
  "history",
  "settings",
];

function extractResetOobCode(): string | null {
  const search = new URLSearchParams(window.location.search);
  if (search.get("oobCode")) return search.get("oobCode");
  const hashParts = window.location.hash.split("?");
  if (hashParts[1]) {
    const hashQuery = new URLSearchParams(hashParts[1]);
    return hashQuery.get("oobCode");
  }
  return null;
}

function getInitialRoute(session: AuthSession | null): AppRoute {
  if (extractResetOobCode()) return "reset-password";
  if (!session || session.needsPasswordSetup || !session.onboardingCompleted) return "auth";
  const hashBase = window.location.hash.replace("#", "").split("?")[0] as AppRoute;
  return VALID_ROUTES.includes(hashBase) ? hashBase : "dashboard";
}

function SeatingAppContent() {
  const [session, setSession] = useState<AuthSession | null>(() => getSavedSession());
  const [resetOobCode, setResetOobCode] = useState<string | null>(() => extractResetOobCode());
  const [route, setRoute] = useState<AppRoute>(() => getInitialRoute(getSavedSession()));
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [showSkeletons, setShowSkeletons] = useState<boolean>(false);

  const isOnboarded = Boolean(session && session.onboardingCompleted && !session.needsPasswordSetup);
  const { data: events = [], isError: eventsError } = useEvents(isOnboarded);
  const activeEventId =
    selectedEventId && events.some((e) => e.event_id === selectedEventId)
      ? selectedEventId
      : (events[0]?.event_id ?? null);

  const { data: summary, isLoading: loadingSummary } = useEventSummary(activeEventId);
  const { data: plans = [] } = usePlans(activeEventId);
  const { data: activeJob } = useOptimizationJob(activeJobId);
  const invalidateEvent = useInvalidateEvent(activeEventId, "plans");

  const startOpt = useStartOptimization(activeEventId);
  const acceptPlan = useAcceptPlan(activeEventId);

  useEffect(() => {
    if (
      activeJob &&
      (activeJob.status === "SUCCEEDED" ||
        activeJob.status === "INFEASIBLE" ||
        activeJob.status === "STALE" ||
        activeJob.status === "FAILED")
    ) {
      invalidateEvent();
    }
  }, [activeJob?.job_id, activeJob?.status]);

  const navigate = (nextRoute: AppRoute) => {
    if (!isOnboarded && nextRoute !== "auth" && nextRoute !== "reset-password") {
      setRoute("auth");
      window.location.hash = "auth";
      return;
    }
    setRoute(nextRoute);
    window.location.hash = nextRoute;
  };

  useEffect(() => {
    return subscribeToAuthSession((nextSess) => {
      setSession(nextSess);
      if (nextSess?.needsPasswordSetup) {
        setRoute("auth");
      }
    });
  }, []);

  useEffect(() => {
    const onHashChange = () => {
      setResetOobCode(extractResetOobCode());
      setRoute(getInitialRoute(session));
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [session]);

  const handleGeneratePlan = (mode: PlanMode = "INITIAL", allowPartial = false) => {
    if (!activeEventId) return;
    startOpt.mutate(
      { mode, allow_partial: allowPartial, time_limit_seconds: 15 },
      {
        onSuccess: ({ job }) => {
          setActiveJobId(job.job_id);
          navigate("results");
        },
      }
    );
  };

  const activeEvent = summary?.event ?? events.find((e) => e.event_id === activeEventId);
  const zones = activeEvent?.zones ?? [
    "Warm Indoor Pavilion",
    "Stage / VIP Front",
    "Accessible Heated Bay",
    "General Indoor Hall",
    "Courtyard Heater Perimeter",
    "Entrance Draft Zone",
  ];

  // Never present an earlier candidate as the result of a pending or failed job.
  const candidatePlan = activeJobId
    ? plans.find((p) => p.plan_version === activeJob?.resulting_plan_version)
    : plans[0] ?? summary?.active_plan ?? undefined;

  const isOptimizing = Boolean(
    activeJob &&
      ["QUEUED", "VALIDATING", "PRECHECK", "SOLVING", "VERIFYING"].includes(activeJob.status)
  );

  const clearResetParams = () => {
    setResetOobCode(null);
    window.history.replaceState({}, document.title, window.location.pathname + "#auth");
  };

  const renderPage = () => {
    if (!isOnboarded || route === "auth" || route === "reset-password") {
      if (route !== "auth" && route !== "reset-password" && !isOnboarded) {
        return (
          <AuthPage
            session={session}
            resetOobCode={resetOobCode}
            onClearResetParams={clearResetParams}
            onAuthenticated={(s) => {
              setSession(s);
              if (s.onboardingCompleted && !s.needsPasswordSetup) {
                navigate("dashboard");
              }
            }}
            onSignedOut={() => {
              setSession(null);
              setSelectedEventId(null);
            }}
          />
        );
      }
    }

    switch (route) {
      case "auth":
      case "reset-password":
        return (
          <AuthPage
            session={session}
            resetOobCode={resetOobCode}
            onClearResetParams={clearResetParams}
            onAuthenticated={(s) => {
              setSession(s);
              if (s.onboardingCompleted && !s.needsPasswordSetup) {
                navigate("dashboard");
              }
            }}
            onSignedOut={() => {
              setSession(null);
              setSelectedEventId(null);
            }}
          />
        );
      case "events":
        return (
          <EventsPage
            events={events}
            activeEventId={activeEventId}
            onSelectEvent={(id) => {
              setSelectedEventId(id);
              setActiveJobId(null);
              navigate("dashboard");
            }}
          />
        );
      case "guests":
        return <GuestsPage eventId={activeEventId} zones={zones} showSkeletons={showSkeletons} />;
      case "tables":
        return (
          <TablesPage
            eventId={activeEventId}
            zones={zones}
            activePlan={summary?.active_plan ?? null}
            showSkeletons={showSkeletons}
          />
        );
      case "constraints":
        return <ConstraintsPage event={activeEvent} />;
      case "planner":
        return (
          <PlannerPage
            eventId={activeEventId}
            zones={zones}
            activePlan={summary?.active_plan ?? candidatePlan ?? null}
            showSkeletons={showSkeletons}
          />
        );
      case "results":
        return (
          <ResultsPage
            job={activeJob}
            candidatePlan={candidatePlan}
            acceptedPlan={summary?.active_plan ?? null}
            eventId={activeEventId}
            acceptedPlanVersion={activeEvent?.accepted_plan_version ?? null}
            onAcceptPlan={(ver) => acceptPlan.mutate(ver)}
            isAccepting={acceptPlan.isPending}
            onNavigate={navigate}
          />
        );
      case "history":
        return (
          <HistoryPage
            eventId={activeEventId}
            acceptedPlanVersion={activeEvent?.accepted_plan_version ?? null}
            onAcceptPlan={(ver) => acceptPlan.mutate(ver)}
            isAccepting={acceptPlan.isPending}
            showSkeletons={showSkeletons}
          />
        );
      case "settings":
        return <SettingsPage event={activeEvent} />;
      case "dashboard":
      default:
        return (
          <DashboardPage
            summary={summary}
            activeJob={activeJob}
            isLoading={loadingSummary}
            showSkeletons={showSkeletons}
            onNavigate={navigate}
            onGeneratePlan={handleGeneratePlan}
            isLaunching={startOpt.isPending}
          />
        );
    }
  };

  return (
    <AppShell
      activeRoute={route}
      onNavigate={navigate}
      events={events}
      activeEventId={activeEventId}
      onSelectEvent={(id) => {
        setSelectedEventId(id);
        setActiveJobId(null);
      }}
      showSkeletons={showSkeletons}
      onToggleSkeletons={() => setShowSkeletons((v) => !v)}
      onGeneratePlan={() => handleGeneratePlan("INITIAL", false)}
      isOptimizing={isOptimizing || startOpt.isPending}
      session={session}
    >
      {eventsError ? (
        <div className="mb-4 p-3 rounded-[var(--radius-md)] bg-[var(--color-warning-bg)] border border-[var(--color-warning-border)] text-xs text-[var(--color-warning-text)]">
          Could not reach the backend API. Ensure <code>scripts/local_api.py</code> is running locally (or configure <code>VITE_API_BASE_URL</code>).
        </div>
      ) : null}

      <AnimatePresence mode="wait">
        <motion.div
          key={`${route}-${showSkeletons ? "skel" : "ready"}`}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.18, ease: "easeOut" }}
        >
          <Suspense fallback={<p role="status">Loading page...</p>}>{renderPage()}</Suspense>
        </motion.div>
      </AnimatePresence>
    </AppShell>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user">
        <SeatingAppContent />
      </MotionConfig>
    </QueryClientProvider>
  );
}

export default App;
