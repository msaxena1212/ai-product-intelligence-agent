import type { Cohort } from "@/lib/api";
import { formatDay, formatNumber, formatPercent } from "@/lib/format";

type Row = { label: string; size: number; rates: (number | null)[] };

/** Combine daily cohorts, weighting each by its size. */
function combine(label: string, cohorts: Cohort[], days: string[]): Row {
  return {
    label,
    size: cohorts.reduce((sum, c) => sum + c.cohort_size, 0),
    rates: days.map((day) => {
      let users = 0;
      let retained = 0;
      for (const cohort of cohorts) {
        const rate = cohort.retention_by_day[day];
        if (rate === null || rate === undefined) continue; // too recent
        users += cohort.cohort_size;
        retained += (rate / 100) * cohort.cohort_size;
      }
      return users ? (retained / users) * 100 : null;
    }),
  };
}

function weekStart(day: string): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 6) % 7));
  return date.toISOString().slice(0, 10);
}

export function RetentionTable({ cohorts }: { cohorts: Cohort[] }) {
  const days = Object.keys(cohorts[0].retention_by_day).sort(
    (a, b) => Number(a.slice(4)) - Number(b.slice(4)),
  );
  const weeks = new Map<string, Cohort[]>();
  for (const cohort of cohorts) {
    const week = weekStart(cohort.cohort_date);
    weeks.set(week, [...(weeks.get(week) ?? []), cohort]);
  }
  const rows = [
    combine("All users", cohorts, days),
    ...[...weeks].map(([week, items]) =>
      combine(`Week of ${formatDay(week)}`, items, days),
    ),
  ];
  const max = Math.max(...rows.flatMap((row) => row.rates.map((r) => r ?? 0)), 1);

  return (
    <div className="overflow-x-auto" tabIndex={0}>
      <table className="w-full min-w-[32rem] border-separate border-spacing-0.5 text-sm tabular-nums">
        <thead>
          <tr className="text-muted">
            <th scope="col" className="py-1 text-left font-medium">
              First seen
            </th>
            <th scope="col" className="px-3 py-1 text-right font-medium">
              Users
            </th>
            {days.map((day) => (
              <th key={day} scope="col" className="py-1 text-center font-medium">
                Day {day.slice(4)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={row.label} className={r ? "font-normal" : "font-semibold"}>
              <th scope="row" className="py-1.5 text-left [font-weight:inherit] whitespace-nowrap">
                {row.label}
              </th>
              <td className="px-3 text-right">{formatNumber(row.size)}</td>
              {row.rates.map((rate, i) => {
                if (rate === null) {
                  return (
                    <td key={days[i]} className="text-center text-muted" title="Too recent to measure">
                      –
                    </td>
                  );
                }
                const level = Math.min(6, Math.floor((rate / max) * 6) + 1);
                return (
                  <td
                    key={days[i]}
                    className="rounded text-center"
                    style={{
                      backgroundColor: `var(--heat-${level})`,
                      color: `var(--heat-ink-${level})`,
                      boxShadow: "inset 0 -3px 0 rgb(0 0 0 / 0.18)",
                    }}
                  >
                    {formatPercent(rate)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
