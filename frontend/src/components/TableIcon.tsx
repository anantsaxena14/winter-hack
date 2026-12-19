import type { TableDto } from "@/types/api";

export function TableIcon({ table, occupied, selected = false }: {
  table: TableDto;
  occupied: number;
  selected?: boolean;
}) {
  const seats = Math.min(table.capacity, 14);
  return (
      <div className="relative flex size-[76px] shrink-0 flex-col items-center justify-center">
        <svg aria-hidden="true" viewBox="0 0 100 100" className="absolute inset-0 size-full">
          <circle cx="50" cy="50" r="28" fill={(selected)?'var(--color-emerald)':table.is_available?'var(--color-emerald-soft)':'var(--color-disabled)'} stroke={(selected)?'var(--color-emerald-hover)':table.is_available?'var(--color-emerald-selected)':'#9b8060'} strokeWidth="1.5"/>
          {Array.from({ length: seats }, (_, i) => {
          const a = i / seats * Math.PI * 2 - Math.PI / 2;
          return <circle key={i} cx={50+38*Math.cos(a)} cy={50+38*Math.sin(a)} r="4.5"
            fill={i < occupied ? "var(--color-wine)" : "var(--color-surface)"}
            stroke={i < table.wheelchair_capacity ? "#275b83" : "#9b8060"}
            strokeWidth={i < table.wheelchair_capacity ? 2 : 1} />;
        })}</svg>
        <div className={`relative text-center ${selected ? "text-paper" : "text-ink"}`}>
          <div title={table.table_id} className="max-w-[38px] truncate text-[9px] font-semibold">{table.table_id}</div>
          <div className="text-[10px] font-bold tabular-nums">{occupied}/{table.capacity}</div>
        </div>
      </div>
  );
}
