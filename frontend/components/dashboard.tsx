"use client";

import { useEffect, useState } from "react";
import {
  listProducts,
  loadDashboard,
  type Account,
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
import { ActivityBlocks, Tilt } from "./depth";
import { EventNamesCard, missingEvents } from "./event-names";
import { Imports } from "./imports";
import { InsightsPanel, Severity } from "./insights";
import { NewProduct } from "./new-product";
import { RetentionTable } from "./retention-table";
import { PAGES, Shell, usePage, type Page } from "./shell";

const RANGES: { label: string; days: RangeDays }[] = [
  { label: "Last 7 days", days: 7 },
  { label: "Last 30 days", days: 30 },
  { label: "All time", days: null },
];
/** Insights, answers and settings always cover all the data. */
const RANGE_PAGES: Page[] = ["overview", "behavior"];
const MAX_FEATURES = 8;

type Loaded = { key: string; productId: string; data?: DashboardData; error?: string };

/** Visitors, who have no account, can look but not change anything. */
export function Dashboard({
  account,
  onSignedOut,
}: {
  account: Account | null;
  onSignedOut: () => void;
}) {
  const canEdit = account !== null;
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
    loadDashboard(productId, days, canEdit, controller.signal).then(
      (data) => setLoaded({ key, productId, data }),
      (error: Error) => {
        if (!controller.signal.aborted) {
          setLoaded({ key, productId, error: error.message });
        }
      },
    );
    return () => controller.abort();
  }, [key, productId, days, canEdit]);

  // Keep showing the previous numbers, dimmed, while the same product reloads.
  const current = loaded?.productId === productId ? loaded : null;
  const loading = current?.key !== key;
  const reload = () => setRefresh((n) => n + 1);
  const error = productsError ?? (loading ? null : current?.error);
  const data = current?.data;
  const product = products?.find((item) => item.id === productId);
  const page = usePage(canEdit);

  return (
    <Shell
      page={page}
      insightCount={data?.insights.insights.length ?? 0}
      email={account?.email ?? null}
      onSignedOut={onSignedOut}
    >
      <div className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-4 sm:px-8">
          <h1 className="mr-auto text-xl font-semibold">{PAGES[page].title}</h1>
          <div className="flex min-w-0 flex-wrap items-center gap-3">
            {products && products.length > 0 && (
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
            )}
            {products && canEdit && (
              <NewProduct
                onCreated={(product) => {
                  setProductId(product.id);
                  reload();
                  window.location.hash = "data"; // the next step is importing events
                }}
              />
            )}
          </div>
        </div>
      </div>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-8" aria-busy={loading}>
        {error ? (
          <div role="alert" className="panel p-8 text-center">
            <p className="font-medium">The dashboard couldn&apos;t load</p>
            <p className="mt-1 text-sm text-muted">{error}</p>
            <button type="button" className="button mt-4" onClick={reload}>
              Try again
            </button>
          </div>
        ) : products?.length === 0 ? (
          <EmptyNote>{canEdit ? "No products yet. Create one, then import a CSV of its events." : "No products to show yet."}</EmptyNote>
        ) : data && product ? (
          <div className={`transition-opacity ${loading ? "opacity-50" : ""}`}>
            {data.overview.total_events > 0 && RANGE_PAGES.includes(page) && (
              <div className="mb-4 flex flex-wrap items-center gap-3">
                <div
                  role="group"
                  aria-label="Date range"
                  className="flex rounded-md border border-axis bg-surface p-0.5"
                >
                  {RANGES.map((range) => (
                    <button
                      key={range.label}
                      type="button"
                      aria-pressed={days === range.days}
                      className="cursor-pointer rounded px-3 py-1 text-sm text-muted hover:text-ink aria-pressed:bg-accent aria-pressed:text-accent-ink"
                      onClick={() => setDays(range.days)}
                    >
                      {range.label}
                    </button>
                  ))}
                </div>
                {data.overview.start_date && data.overview.end_date && (
                  <span className="text-sm text-muted">
                    {formatDay(data.overview.start_date)} – {formatDay(data.overview.end_date)} (UTC)
                  </span>
                )}
              </div>
            )}
            <Pages key={product.id} page={page} product={product} data={data} canEdit={canEdit} onChanged={reload} />
          </div>
        ) : (
          <EmptyNote>Loading…</EmptyNote>
        )}
      </main>
    </Shell>
  );
}

function Pages({
  page,
  product,
  data,
  canEdit,
  onChanged,
}: {
  page: Page;
  product: Product;
  data: DashboardData;
  canEdit: boolean;
  onChanged: () => void;
}) {
  const empty = data.overview.total_events === 0;
  const missing = empty ? [] : missingEvents(product, data.events);

  // Every page stays mounted, so an answer or an upload result is still there
  // after a visit to another page.
  return (
    <>
      {empty && page !== "data" && (
        <div className="panel p-8 text-center">
          <p className="font-medium">This product has no events yet</p>
          {canEdit && (
            <>
              <p className="mt-1 text-sm text-muted">Import a CSV of its events to see its metrics.</p>
              <a href="#data" className="button-primary mt-4 inline-block">
                Import events
              </a>
            </>
          )}
        </div>
      )}
      {missing.length > 0 && (
        <p className="mb-4 rounded-lg bg-medium px-4 py-3 text-sm text-medium-ink">
          ⚠ This product&apos;s data has no {missing.map((name) => `“${name}”`).join(" or ")} events,
          so some figures are missing or wrong.{" "}
          {canEdit && page !== "data" && (
            <a href="#data" className="font-medium underline">
              Choose the right events
            </a>
          )}
        </p>
      )}
      {!empty && (
        <>
          <div hidden={page !== "overview"} className="page-turn">
            <Overview product={product} data={data} />
          </div>
          <div hidden={page !== "insights"} className="page-turn">
            <InsightsPanel data={data.insights} />
          </div>
          <div hidden={page !== "behavior"} className="page-turn">
            <Behavior data={data} />
          </div>
          <div hidden={page !== "ask"} className="page-turn">
            <Ask productId={product.id} />
          </div>
        </>
      )}
      {canEdit && (
        <div hidden={page !== "data"} className="page-turn space-y-4">
          {!empty && <EventNamesCard product={product} events={data.events} onSaved={onChanged} />}
          <Imports key="imports" productId={product.id} jobs={data.jobs} onImported={onChanged} />
        </div>
      )}
    </>
  );
}

function Overview({ product, data }: { product: Product; data: DashboardData }) {
  const { overview, activation } = data;
  const findings = data.insights.insights;
  const latest = overview.end_date ? formatDay(overview.end_date) : "the latest day";
  const tiles = [
    { color: "[--slab:var(--card-blue)]", label: "Daily active users", value: formatNumber(overview.dau), note: `On ${latest}` },
    { color: "[--slab:var(--card-indigo)]", label: "Weekly active users", value: formatNumber(overview.wau), note: `7 days to ${latest}` },
    { color: "[--slab:var(--card-cyan)]", label: "Monthly active users", value: formatNumber(overview.mau), note: `30 days to ${latest}` },
    { color: "[--slab:var(--card-teal)]", label: "Stickiness", value: formatPercent(overview.stickiness_ratio), note: "Daily ÷ monthly users" },
    {
      color: "[--slab:var(--card-violet)]",
      label: "Activation rate",
      value: activation.total_signups ? formatPercent(activation.activation_rate_pct) : "–",
      note: `${formatNumber(activation.activated_users)} of ${formatNumber(activation.total_signups)} new users`,
    },
    {
      color: "[--slab:var(--card-pink)]",
      label: "Time to activate",
      value:
        activation.median_time_to_activation_minutes === null
          ? "–"
          : formatMinutes(activation.median_time_to_activation_minutes),
      note: "Median",
    },
  ];

  return (
    <div className="space-y-5">
      <section
        aria-label="Summary"
        className="grid items-center gap-x-8 overflow-hidden rounded-xl bg-hero p-6 text-white sm:p-8 md:grid-cols-2"
      >
        <div>
          <h2 className="text-3xl font-semibold tracking-tight text-balance">
            {formatNumber(overview.mau)} people used {product.name} in 30 days
          </h2>
          {findings[0] && (
            <p className="mt-3 text-hero-muted">
              Biggest problem found: <span className="text-white">{findings[0].title}</span>
            </p>
          )}
          <div className="mt-6 flex flex-wrap gap-3">
            <a
              href="#insights"
              className="rounded-md bg-white px-4 py-2 text-sm font-medium text-hero hover:bg-hero-muted"
            >
              See insights
            </a>
            <a
              href="#ask"
              className="rounded-md border border-hero-muted px-4 py-2 text-sm font-medium hover:bg-white/10"
            >
              Ask a question
            </a>
          </div>
        </div>
        <figure>
          <ActivityBlocks days={overview.activity_trend} />
          <figcaption className="text-center text-xs text-hero-muted">
            Active users each day. One row is a week; the newest is in yellow.
          </figcaption>
        </figure>
      </section>

      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        {tiles.map((tile) => (
          <Tilt key={tile.label} className={`slab flex flex-col rounded-xl bg-(--slab) p-4 text-white ${tile.color}`}>
            <dt className="grow text-sm">{tile.label}</dt>
            <dd className="mt-1 text-3xl font-semibold tracking-tight">{tile.value}</dd>
            <dd className="mt-1 text-xs">{tile.note}</dd>
          </Tilt>
        ))}
      </dl>

      <Card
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

      {findings.length > 0 && (
        <section aria-label="Findings" className="panel p-5">
          <div className="flex items-baseline justify-between gap-4">
            <h2 className="font-semibold">Worth a look</h2>
            <a href="#insights" className="text-sm font-medium text-accent-text hover:underline">
              See the evidence
            </a>
          </div>
          <ul className="mt-3 divide-y divide-line">
            {findings.map((finding) => (
              <li key={finding.title} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5 text-sm">
                <Severity level={finding.severity} />
                {finding.title}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function Behavior({ data }: { data: DashboardData }) {
  const { features, funnel, cohorts } = data;
  const entered = funnel[0]?.user_count ?? 0;

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card
        className="[--series:var(--series-violet)]"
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
        className="[--series:var(--series-teal)]"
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
