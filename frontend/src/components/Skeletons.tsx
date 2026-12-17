import { Card } from "./Primitives";

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton-pulse rounded-[var(--radius-sm)] ${className}`} aria-hidden="true" />;
}

export function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-label="Loading dashboard">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-5 border-b border-[var(--color-border)]">
        <div className="space-y-2">
          <Skeleton className="h-7 w-64" />
          <Skeleton className="h-4 w-96 max-w-full" />
        </div>
        <Skeleton className="h-10 w-52" />
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.from({ length: 8 }).map((_, idx) => (
          <Card key={idx} className="space-y-2.5">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-7 w-20" />
            <Skeleton className="h-3 w-32" />
          </Card>
        ))}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2 space-y-3">
          <Skeleton className="h-5 w-44" />
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-11 w-full" />
          ))}
        </Card>
        <Card className="space-y-3">
          <Skeleton className="h-5 w-40" />
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-9 w-full" />
        </Card>
      </div>
    </div>
  );
}

export function TableListSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <Card className="space-y-3" aria-label="Loading list">
      <div className="flex items-center justify-between gap-4 pb-3 border-b border-[var(--color-border)]">
        <Skeleton className="h-9 w-64" />
        <Skeleton className="h-9 w-36" />
      </div>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="grid grid-cols-12 gap-3 items-center py-2">
          <Skeleton className="h-4 col-span-3" />
          <Skeleton className="h-4 col-span-2" />
          <Skeleton className="h-5 col-span-2" />
          <Skeleton className="h-4 col-span-3" />
          <Skeleton className="h-7 col-span-2" />
        </div>
      ))}
    </Card>
  );
}

export function PlannerSkeleton() {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-4" aria-label="Loading interactive seating planner">
      <Card className="lg:col-span-3 h-[520px] flex flex-col justify-between">
        <div className="flex items-center justify-between">
          <Skeleton className="h-8 w-56" />
          <Skeleton className="h-8 w-32" />
        </div>
        <div className="grid grid-cols-3 gap-6 my-auto px-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="flex flex-col items-center gap-2">
              <Skeleton className="h-24 w-24 rounded-full" />
              <Skeleton className="h-3 w-20" />
            </div>
          ))}
        </div>
        <Skeleton className="h-4 w-72" />
      </Card>
      <Card className="h-[520px] space-y-3">
        <Skeleton className="h-5 w-40" />
        <Skeleton className="h-9 w-full" />
        {Array.from({ length: 7 }).map((_, i) => (
          <Skeleton key={i} className="h-12 w-full" />
        ))}
      </Card>
    </div>
  );
}

export function HistorySkeleton() {
  return (
    <div className="space-y-4" aria-label="Loading optimization history">
      {Array.from({ length: 3 }).map((_, i) => (
        <Card key={i} className="space-y-3">
          <div className="flex justify-between">
            <Skeleton className="h-5 w-48" />
            <Skeleton className="h-5 w-24" />
          </div>
          <div className="grid grid-cols-4 gap-3">
            <Skeleton className="h-12" />
            <Skeleton className="h-12" />
            <Skeleton className="h-12" />
            <Skeleton className="h-12" />
          </div>
        </Card>
      ))}
    </div>
  );
}
