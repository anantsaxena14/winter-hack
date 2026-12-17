import { useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AnimatePresence, motion, MotionConfig } from "motion/react";
import { PREVIEW_EVENTS } from "@/features/preview/samplePreviewData";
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
import type { AppRoute } from "@/types/ui";

const queryClient = new QueryClient();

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

function getInitialRoute(): AppRoute {
  const hash = window.location.hash.replace("#", "") as AppRoute;
  return VALID_ROUTES.includes(hash) ? hash : "dashboard";
}

export function App() {
  const [route, setRoute] = useState<AppRoute>(getInitialRoute);
  const [activeEventId, setActiveEventId] = useState<string>(PREVIEW_EVENTS[0].id);
  const [showSkeletons, setShowSkeletons] = useState<boolean>(false);

  const activeEvent =
    PREVIEW_EVENTS.find((ev) => ev.id === activeEventId) ?? PREVIEW_EVENTS[0];

  const navigate = (nextRoute: AppRoute) => {
    setRoute(nextRoute);
    window.location.hash = nextRoute;
  };

  useEffect(() => {
    const onHashChange = () => setRoute(getInitialRoute());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const renderPage = () => {
    switch (route) {
      case "auth":
        return <AuthPage onContinue={() => navigate("dashboard")} />;
      case "events":
        return (
          <EventsPage
            events={PREVIEW_EVENTS}
            activeEventId={activeEvent.id}
            onSelectEvent={(id) => {
              setActiveEventId(id);
              navigate("dashboard");
            }}
          />
        );
      case "guests":
        return <GuestsPage showSkeletons={showSkeletons} />;
      case "tables":
        return <TablesPage showSkeletons={showSkeletons} />;
      case "constraints":
        return <ConstraintsPage />;
      case "planner":
        return <PlannerPage showSkeletons={showSkeletons} />;
      case "results":
        return <ResultsPage onNavigate={navigate} />;
      case "history":
        return <HistoryPage showSkeletons={showSkeletons} />;
      case "settings":
        return <SettingsPage event={activeEvent} />;
      case "dashboard":
      default:
        return (
          <DashboardPage
            event={activeEvent}
            showSkeletons={showSkeletons}
            onNavigate={navigate}
            onGeneratePlan={() => navigate("results")}
          />
        );
    }
  };

  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user">
        <AppShell
          activeRoute={route}
          onNavigate={navigate}
          events={PREVIEW_EVENTS}
          activeEvent={activeEvent}
          onSelectEvent={setActiveEventId}
          showSkeletons={showSkeletons}
          onToggleSkeletons={() => setShowSkeletons((v) => !v)}
          onGeneratePlan={() => navigate("results")}
        >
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
      </MotionConfig>
    </QueryClientProvider>
  );
}

export default App;
