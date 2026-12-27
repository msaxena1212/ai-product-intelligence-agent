export type Bar = {
  key: string;
  label: string;
  note?: string;
  /** Bar length as a percentage of the full width. */
  percent: number;
  value: string;
  tooltip: string;
};

export function BarList({ bars }: { bars: Bar[] }) {
  return (
    <ul className="space-y-1">
      {bars.map((bar) => (
        <li
          key={bar.key}
          tabIndex={0}
          aria-label={`${bar.label}: ${bar.value}. ${bar.tooltip}`}
          className="group relative grid grid-cols-[minmax(6rem,9rem)_1fr] items-center gap-3 rounded-md py-1.5"
        >
          <div className="min-w-0 text-sm">
            <div className="truncate" title={bar.label}>
              {bar.label}
            </div>
            {bar.note && <div className="text-xs text-muted">{bar.note}</div>}
          </div>
          {/* Right padding leaves room for the value after a full-width bar. */}
          <div className="flex items-center border-l border-axis pr-14">
            <div
              className={`h-5 shrink-0 transition-[filter] group-hover:brightness-110 ${bar.percent > 0 ? "bar3d" : ""}`}
              style={{ width: `${bar.percent}%` }}
            />
            <span className="ml-3.5 text-sm font-medium tabular-nums">
              {bar.value}
            </span>
          </div>
          <div className="pointer-events-none absolute right-0 bottom-full z-10 hidden rounded-lg border border-line bg-surface px-3 py-2 text-sm shadow-md group-hover:block group-focus-visible:block">
            {bar.tooltip}
          </div>
        </li>
      ))}
    </ul>
  );
}
