import type { Insight, Insights } from "@/lib/api";
import { formatDay, formatNumber, formatPercent } from "@/lib/format";
import { BarList } from "./bar-list";

export function InsightsPanel({ data }: { data: Insights }) {
  const { insights, skipped, checks_run: checksRun } = data;

  return (
    <section aria-label="Insights" className="min-w-0 rounded-xl border border-line bg-surface p-5">
      <h2 className="font-semibold">Insights</h2>
      <p className="mt-0.5 text-sm text-muted">
        Problems found in all imported data, whatever date range is selected
      </p>

      {insights.length > 0 ? (
        <ul className="mt-2 divide-y divide-line">
          {insights.map((insight) => (
            <InsightRow key={insight.title} insight={insight} />
          ))}
        </ul>
      ) : (
        <p className="py-6 text-sm">
          {checksRun > 0
            ? `No problems found by the ${checksRun} ${checksRun === 1 ? "check" : "checks"} that ran.`
            : "There isn't enough data to check for problems yet."}
        </p>
      )}

      {skipped.length > 0 && (
        <details className="border-t border-line pt-3 text-sm text-muted">
          <summary className="cursor-pointer">
            {skipped.length} {skipped.length === 1 ? "check" : "checks"} couldn&apos;t run
          </summary>
          <ul className="mt-2 space-y-1">
            {skipped.map((item) => (
              <li key={item.check}>
                {item.check}: {item.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function InsightRow({ insight }: { insight: Insight }) {
  const { evidence, recommendation } = insight;
  const largest = Math.max(1, ...evidence.groups.map((group) => group.count));

  return (
    <li className="grid gap-x-8 gap-y-4 py-5 lg:grid-cols-2">
      <div>
        <p className="text-xs text-muted">
          {insight.severity === "high" ? "▲ High priority" : "■ Medium priority"}
        </p>
        <h3 className="mt-1 font-medium">{insight.title}</h3>
        <p className="mt-1 text-sm">{insight.description}</p>
        <p className="mt-3 text-sm">
          <span className="font-medium">Try this: {recommendation.title}.</span>{" "}
          <span className="text-muted">{recommendation.description}</span>
        </p>
        <p className="mt-1 text-sm text-muted">Measure it by: {recommendation.success_metric}</p>
      </div>
      <div className="min-w-0">
        <p className="mb-2 text-sm text-muted">
          {evidence.measure}, {formatDay(evidence.start_date)} – {formatDay(evidence.end_date)}
        </p>
        <BarList
          bars={evidence.groups.map((group) => {
            const counts =
              group.total === null
                ? `${formatNumber(group.count)} people`
                : `${formatNumber(group.count)} of ${formatNumber(group.total)}`;
            return {
              key: group.label,
              label: group.label,
              note: group.total === null ? undefined : counts,
              percent: group.pct ?? (group.count / largest) * 100,
              value: group.pct === null ? formatNumber(group.count) : formatPercent(group.pct),
              tooltip: counts,
            };
          })}
        />
        {evidence.p_value !== null && (
          <p className="mt-2 text-xs text-muted">
            A difference this large is unlikely to be chance (p {pValue(evidence.p_value)}).
          </p>
        )}
      </div>
    </li>
  );
}

const pValue = (p: number) => (p < 0.001 ? "< 0.001" : `= ${p.toFixed(3)}`);
