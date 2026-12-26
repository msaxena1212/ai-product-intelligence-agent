"use client";

import { useEffect, useState } from "react";
import {
  listProducts,
  loadDashboard,
  type DashboardData,
  type Product,
  type RangeDays,
} from "@/lib/api";
import {
  formatDay,
  formatMinutes,
  formatNumber,
  formatPercent,
  humanize,
} from "@/lib/format";
import { ActivityChart } from "./activity-chart";
import { Ask } from "./ask";
import { BarList } from "./bar-list";
import { Card, EmptyNote } from "./card";
import { EventNamesCard, missingEvents } from "./event-names";
import { Imports } from "./imports";
import { InsightsPanel } from "./insights";
import { NewProduct } from "./new-product";
import { RetentionTable } from "./retention-table";
import { SignOut } from "./sign-in";

const RANGES: { label: string; days: RangeDays }[] = [
  { label: "Last 7 days", days: 7 },
  { label: "Last 30 days", days: 30 },
  { label: "All time", days: null },
];
const MAX_FEATURES = 8;

type Loaded = { key: string; productId: string; data?: DashboardData; error?: string };

export function Dashboard({ email, onSignedOut }: { email: string; onSignedOut: () => void }) {
  const [products, setProducts] = useState<Product[] | null>(null);
  const [productsError, setProductsError] = useState<string | null>(null);
  const [productId, setProductId] = useState<string | null>(null);
  const [days, setDays] = useState<RangeDays>(null);
  const [refresh, setRefresh] = useState(0);
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listProducts(controller.signal).then(
      (items) => {
        setProducts(items);
        setProductsError(null);
        setProductId((current) => current ?? items[0]?.id ?? null);
      },
      (error: Error) => {
        if (!controller.signal.aborted) setProductsError(error.message);
      },
    );
    return () => controller.abort();
  }, [refresh]);

  const key = `${productId}|${days}|${refresh}`;
  useEffect(() => {
    if (!productId) return;
    const controller = new AbortController();
    loadDashboard(productId, days, controller.signal).then(
      (data) => setLoaded({ key, productId, data }),
      (error: Error) => {
        if (!controller.signal.aborted) {
          setLoaded({ key, productId, error: error.message });
        }
      },
    );
    return () => controller.abort();
  }, [key, productId, days]);

  // Keep showing the previous numbers, dimmed, while the same product reloads.
  const current = loaded?.productId === productId ? loaded : null;
  const loading = current?.key !== key;
  const reload = () => setRefresh((n) => n + 1);
  const error = productsError ?? (loading ? null : current?.error);
  const data = current?.data;
  const product = products?.find((item) => item.id === productId);

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Product Intelligence</h1>
        <SignOut email={email} onSignedOut={onSignedOut} />
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-3">
        {products && products.length > 0 && (
          <>
            <select
              aria-label="Product"
              className="button max-w-full"
              value={productId ?? ""}
              onChange={(event) => setProductId(event.target.value)}
            >
              {products.map((product) => (
                <option key={product.id} value={product.id}>
                  {product.name}
                </option>
              ))}
            </select>
            <div role="group" aria-label="Date range" className="flex rounded-md border border-axis bg-surface p-0.5">
              {RANGES.map((range) => (
                <button
                  key={range.label}
                  type="button"
                  aria-pressed={days === range.days}
                  className="rounded px-3 py-1 text-sm text-muted hover:text-ink aria-pressed:bg-ink aria-pressed:text-surface"
                  onClick={() => setDays(range.days)}
                >
                  {range.label}
                </button>
              ))}
            </div>
          </>
        )}
        {products && (
          <NewProduct
            onCreated={(product) => {
              setProductId(product.id);
              reload();
            }}
          />
        )}
        {data?.overview.start_date && data.overview.end_date && (
          <span className="text-sm text-muted">
            {formatDay(data.overview.start_date)} – {formatDay(data.overview.end_date)} (UTC)
          </span>
        )}
      </div>

      <main className="mt-6" aria-busy={loading}>
        {error ? (
          <div role="alert" className="rounded-xl border border-line bg-surface p-8 text-center">
            <p className="font-medium">The dashboard couldn&apos;t load</p>
            <p className="mt-1 text-sm text-muted">{error}</p>
            <button type="button" className="button mt-4" onClick={reload}>
              Try again
            </button>
          </div>
        ) : products?.length === 0 ? (
          <EmptyNote>No products yet. Create one, then import a CSV of its events.</EmptyNote>
        ) : data && product ? (
          <div className={`transition-opacity ${loading ? "opacity-50" : ""}`}>
            <Panels key={product.id} product={product} data={data} onChanged={reload} />
          </div>
        ) : (
          <EmptyNote>Loading…</EmptyNote>
        )}
      </main>
    </div>
  );
}

function Panels({
  product,
  data,
  onChanged,
}: {
  product: Product;
  data: DashboardData;
  onChanged: () => void;
}) {
  const missing = missingEvents(product, data.events);
  // Imports stays in the same place in both cases, so the result of the first
  // import is still shown once the metrics appear.
  return (
    <div className="space-y-4">
      {data.overview.total_events === 0 ? (
        <EmptyNote>This product has no events yet. Import a CSV to see its metrics.</EmptyNote>
      ) : (
        <>
          {missing.length > 0 && (
            <p className="rounded-xl border border-line bg-surface p-5 text-sm">
              ⚠ This product&apos;s data has no {missing.map((name) => `“${name}”`).join(" or ")} events,
              so some figures are missing or wrong.{" "}
              <a href="#event-names" className="underline">
                Choose the right events
              </a>
            </p>
          )}
          <InsightsPanel data={data.insights} />
          <Ask productId={product.id} />
          <Metrics data={data} />
          <EventNamesCard product={product} events={data.events} onSaved={onChanged} />
        </>
      )}
      <Imports productId={product.id} jobs={data.jobs} onImported={onChanged} />
    </div>
  );
}

function Metrics({ data }: { data: DashboardData }) {
  const { overview, activation, features, funnel, cohorts } = data;
  const entered = funnel[0]?.user_count ?? 0;
  const latest = overview.end_date ? formatDay(overview.end_date) : "the latest day";
  const tiles = [
    { label: "Daily active users", value: formatNumber(overview.dau), note: `On ${latest}` },
    { label: "Weekly active users", value: formatNumber(overview.wau), note: `7 days to ${latest}` },
    { label: "Monthly active users", value: formatNumber(overview.mau), note: `30 days to ${latest}` },
    { label: "Stickiness", value: formatPercent(overview.stickiness_ratio), note: "Daily ÷ monthly users" },
    {
      label: "Activation rate",
      value: activation.total_signups ? formatPercent(activation.activation_rate_pct) : "–",
      note: `${formatNumber(activation.activated_users)} of ${formatNumber(activation.total_signups)} new users`,
    },
    {
      label: "Time to activate",
      value:
        activation.median_time_to_activation_minutes === null
          ? "–"
          : formatMinutes(activation.median_time_to_activation_minutes),
      note: "Median",
    },
  ];

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:col-span-2 lg:grid-cols-6">
        {tiles.map((tile) => (
          <div key={tile.label} className="flex flex-col rounded-xl border border-line bg-surface p-4">
            <dt className="text-sm text-muted">{tile.label}</dt>
            <dd className="mt-1 text-2xl font-semibold">{tile.value}</dd>
            <dd className="mt-1 text-xs text-muted">{tile.note}</dd>
          </div>
        ))}
      </dl>

      <Card
        className="lg:col-span-2"
        title="Daily active users"
        description="People with at least one event each day"
        table={{
          columns: ["Date", "Active users", "Events"],
          rows: overview.activity_trend.map((day) => [
            formatDay(day.date, true),
            formatNumber(day.active_users),
            formatNumber(day.total_events),
          ]),
        }}
      >
        <ActivityChart data={overview.activity_trend} />
      </Card>

      <Card
        title="Conversion funnel"
        description="New users who completed each step, in order"
        table={
          entered
            ? {
                columns: ["Step", "Users", "Of previous", "Of all"],
                rows: funnel.map((step) => [
                  humanize(step.step_name),
                  formatNumber(step.user_count),
                  formatPercent(step.conversion_from_prev_pct),
                  formatPercent(step.overall_conversion_pct),
                ]),
              }
            : undefined
        }
      >
        {entered ? (
          <BarList
            bars={funnel.map((step, i) => ({
              key: step.step_name,
              label: humanize(step.step_name),
              note: i ? `${formatPercent(step.conversion_from_prev_pct)} of previous step` : undefined,
              percent: step.overall_conversion_pct,
              value: formatNumber(step.user_count),
              tooltip: `${formatPercent(step.overall_conversion_pct)} of everyone who started`,
            }))}
          />
        ) : (
          <EmptyNote>
            No “{funnel[0]?.step_name}” events in this period, so there is no funnel to show.
          </EmptyNote>
        )}
      </Card>

      <Card
        title="Feature adoption"
        description={
          features.length > MAX_FEATURES
            ? `Share of active users, top ${MAX_FEATURES} of ${features.length} features`
            : "Share of active users who used each feature"
        }
        table={{
          columns: ["Feature", "Adoption", "Users", "Events"],
          rows: features.map((feature) => [
            humanize(feature.feature_name),
            formatPercent(feature.adoption_rate_pct),
            formatNumber(feature.unique_users),
            formatNumber(feature.total_events),
          ]),
        }}
      >
        <BarList
          bars={features.slice(0, MAX_FEATURES).map((feature) => ({
            key: feature.feature_name,
            label: humanize(feature.feature_name),
            percent: feature.adoption_rate_pct,
            value: formatPercent(feature.adoption_rate_pct),
            tooltip: `${formatNumber(feature.unique_users)} users, ${formatNumber(feature.total_events)} events`,
          }))}
        />
      </Card>

      <Card
        className="lg:col-span-2"
        title="Retention"
        description="Share of users active again exactly this many days after they were first seen. A dash means it is too soon to tell."
      >
        {cohorts.length > 0 ? (
          <RetentionTable cohorts={cohorts} />
        ) : (
          <EmptyNote>No new users in this period.</EmptyNote>
        )}
      </Card>
    </div>
  );
}
