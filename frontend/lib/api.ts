/** By default, the API on the same host name as this page: the browser only
 * sends the sign-in cookie when both are on the same site. */
const apiUrl = () =>
  process.env.NEXT_PUBLIC_API_URL || `http://${window.location.hostname}:8000/api/v1`;

/** Fired on `window` when the API says the session has ended. */
export const SIGNED_OUT = "signed-out";

export type Account = { email: string };

/** Which of the product's own events mark each step. */
export type EventNames = {
  signup_event: string;
  activation_event: string;
  usage_event: string;
};

export type Product = EventNames & { id: string; name: string; slug: string };

export type EventCount = { event_name: string; users: number };

export type DailyActivity = {
  date: string;
  active_users: number;
  total_events: number;
};

export type Overview = {
  dau: number;
  wau: number;
  mau: number;
  stickiness_ratio: number;
  total_events: number;
  total_users: number;
  start_date: string | null;
  end_date: string | null;
  activity_trend: DailyActivity[];
};

export type Activation = {
  total_signups: number;
  activated_users: number;
  activation_rate_pct: number;
  median_time_to_activation_minutes: number | null;
  activation_event: string;
  attribution_window_days: number;
};

export type Feature = {
  feature_name: string;
  unique_users: number;
  total_events: number;
  adoption_rate_pct: number;
};

export type FunnelStep = {
  step_order: number;
  step_name: string;
  user_count: number;
  conversion_from_prev_pct: number;
  overall_conversion_pct: number;
};

export type Cohort = {
  cohort_date: string;
  cohort_size: number;
  retention_by_day: Record<string, number | null>;
};

export type IngestionJob = {
  id: string;
  filename: string;
  status: string;
  total_rows: number;
  accepted_rows: number;
  rejected_rows: number;
  created_at: string;
  error_summary: { errors?: { row: number | null; error: string }[] } | null;
};

export type Insight = {
  insight_type: string;
  severity: "high" | "medium";
  title: string;
  description: string;
  evidence: {
    measure: string;
    start_date: string;
    end_date: string;
    groups: { label: string; count: number; total: number | null; pct: number | null }[];
    p_value: number | null;
  };
  recommendation: { title: string; description: string; success_metric: string };
};

export type Insights = {
  checks_run: number;
  skipped: { check: string; reason: string }[];
  insights: Insight[];
};

export type DashboardData = {
  insights: Insights;
  overview: Overview;
  activation: Activation;
  features: Feature[];
  funnel: FunnelStep[];
  cohorts: Cohort[];
  jobs: IngestionJob[];
  events: EventCount[];
};

export type AssistantStatus = { ready: boolean; model: string; reason: string | null };

export type Answer = {
  /** Worked out by code. */
  answer: string;
  /** The model's own wording. */
  comment: string | null;
  period: string | null;
  facts: { label: string; value: string }[];
  /** The model's comment had a number that isn't in the figures. */
  withheld: boolean;
};

/** Number of days up to the newest event, or null for everything. */
export type RangeDays = 7 | 30 | null;

function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg).replace(/^Value error, /, "");
  const message = (detail as { message?: unknown } | undefined)?.message;
  if (typeof message === "string") return message;
  return `The API returned an error (${status}).`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiUrl()}${path}`, { ...init, credentials: "include" });
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new Error(
      `Can't reach the API at ${apiUrl()}. Check that the backend is running.`,
    );
  }
  const body = await response.json().catch(() => null);
  if (response.status === 401 && path !== "/auth/login") {
    window.dispatchEvent(new Event(SIGNED_OUT));
  }
  if (!response.ok) throw new Error(errorMessage(response.status, body));
  return body as T;
}

/** The signed-in account, or null. */
export function getAccount(signal?: AbortSignal) {
  return request<Account | null>("/auth/me", { signal });
}

export function signIn(email: string, password: string) {
  return request<Account>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export function signOut() {
  return request<null>("/auth/logout", { method: "POST" });
}

export function listProducts(signal?: AbortSignal) {
  return request<Product[]>("/products", { signal });
}

export function createProduct(name: string, slug: string) {
  return request<Product>("/products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, slug }),
  });
}

export function saveEventNames(productId: string, names: EventNames) {
  return request<Product>(`/products/${productId}/event-names`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(names),
  });
}

export function uploadCsv(productId: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<IngestionJob>(`/products/${productId}/ingestion/csv`, {
    method: "POST",
    body: form,
  });
}

export function getAssistantStatus(signal?: AbortSignal) {
  return request<AssistantStatus>("/assistant/status", { signal });
}

export function askQuestion(productId: string, question: string) {
  return request<Answer>(`/products/${productId}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

export async function loadDashboard(
  productId: string,
  days: RangeDays,
  signedIn: boolean,
  signal: AbortSignal,
): Promise<DashboardData> {
  const get = <T>(name: string, query = "") =>
    request<T>(`/products/${productId}/analytics/${name}${query}`, { signal });

  // Ranges end at the newest event, so older datasets still show data.
  let query = "";
  let overview = await get<Overview>("overview");
  if (days && overview.end_date) {
    const start = new Date(`${overview.end_date}T00:00:00Z`);
    start.setUTCDate(start.getUTCDate() - (days - 1));
    query = `?start_date=${start.toISOString().slice(0, 10)}&end_date=${overview.end_date}`;
    overview = await get<Overview>("overview", query);
  }

  const [insights, activation, features, funnel, retention, jobs, events] = await Promise.all([
    get<Insights>("insights"),
    get<Activation>("activation", query),
    get<{ features: Feature[] }>("features", query),
    get<{ steps: FunnelStep[] }>("funnel", query),
    get<{ cohorts: Cohort[] }>("retention", query),
    signedIn ? get<IngestionJob[]>("jobs") : [], // private
    get<EventCount[]>("event-names"),
  ]);

  return {
    insights,
    overview,
    activation,
    features: features.features,
    funnel: funnel.steps,
    cohorts: retention.cohorts,
    jobs,
    events,
  };
}
