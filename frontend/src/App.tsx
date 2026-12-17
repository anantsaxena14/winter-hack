import { useEffect, useState } from "react";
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
import { ConstraintsPage } from "@/pages/ConstraintsPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { EventsPage } from "@/pages/EventsPage";
import { GuestsPage } from "@/pages/GuestsPage";
import { HistoryPage } from "@/pages/HistoryPage";
import { PlannerPage } from "@/pages/PlannerPage";
import { ResultsPage } from "@/pages/ResultsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { TablesPage } from "@/pages/TablesPage";
import { getSavedSession, type AuthSession } from "@/services/auth";
import type { PlanMode } from "@/types/api";
import type { AppRoute } from "@/types/ui";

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

function getInitialRoute(hasSession: boolean): AppRoute {
  if (!hasSession) return "auth";
  const hash = window.location.hash.replace("#", "") as AppRoute;
  return VALID_ROUTES.includes(hash) ? hash : "dashboard";
}

function SeatingAppContent() {
  const [session, setSession] = useState<AuthSession | null>(() => getSavedSession());
  const [route, setRoute] = useState<AppRoute>(() => getInitialRoute(Boolean(getSavedSession())));
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [showSkeletons, setShowSkeletons] = useState<boolean>(false);

  const { data: events = [], isError: eventsError } = useEvents(Boolean(session));
  const activeEventId =
    selectedEventId && events.some((e) => e.event_id === selectedEventId)
      ? selectedEventId
      : (events[0]?.event_id ?? null);

  const { data: summary, isLoading: loadingSummary } = useEventSummary(activeEventId);
  const { data: plans = [] } = usePlans(activeEventId);
  const { data: activeJob } = useOptimizationJob(activeJobId);
  const invalidateEvent = useInvalidateEvent(activeEventId);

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
  }, [activeJob?.status]);

  const navigate = (nextRoute: AppRoute) => {
    setRoute(nextRoute);
    window.location.hash = nextRoute;
  };

  useEffect(() => {
    const onHashChange = () => setRoute(getInitialRoute(Boolean(session)));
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

  const candidatePlan =
    (activeJob?.resulting_plan_version
      ? plans.find((p) => p.plan_version === activeJob.resulting_plan_version)
      : undefined) ??
    plans[0] ??
    summary?.active_plan ??
    undefined;

  const isOptimizing = Boolean(
    activeJob &&
      ["QUEUED", "VALIDATING", "PRECHECK", "SOLVING", "VERIFYING"].includes(activeJob.status)
  );

  const renderPage = () => {
    if (!session && route !== "auth") {
      return (
        <AuthPage
          session={null}
          onAuthenticated={(s) => {
            setSession(s);
            navigate("dashboard");
          }}
          onSignedOut={() => setSession(null)}
        />
      );
    }

    switch (route) {
      case "auth":
        return (
          <AuthPage
            session={session}
            onAuthenticated={(s) => {
              setSession(s);
              navigate("dashboard");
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
          {renderPage()}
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
