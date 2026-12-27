"use client";

import { useEffect, useSyncExternalStore, type ReactNode } from "react";
import { SignOut } from "./sign-in";

/** Icons are drawn on a 20 by 20 grid. */
export const PAGES = {
  overview: { title: "Overview", icon: "M3 11h5V3H3zM12 17h5V9h-5zM3 17h5v-3H3zM12 6h5V3h-5z" },
  insights: { title: "Insights", icon: "M7.5 14.5h5M8 17.5h4M10 2.5a5 5 0 0 0-3 9l.5 3h5l.5-3a5 5 0 0 0-3-9z" },
  behavior: { title: "Funnel & retention", icon: "M2.5 4h15l-5.5 6.5V16l-4 1.5v-7z" },
  ask: { title: "Ask a question", icon: "M3 4h14v9.5H9L5 17v-3.5H3z" },
  data: { title: "Data", icon: "M10 3v9M6.5 8.5 10 12l3.5-3.5M3 13v4h14v-4" },
} as const;

export type Page = keyof typeof PAGES;

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

function readPage(): Page {
  const name = window.location.hash.slice(1);
  return Object.hasOwn(PAGES, name) ? (name as Page) : "overview";
}

/** Where the owner signs in. Visitors don't need it, so nothing links to it. */
const SIGN_IN = "#sign-in";
export const useSignInPage = () =>
  useSyncExternalStore(subscribe, () => window.location.hash === SIGN_IN, () => false);

/** The page named in the address, so reloading and the back button work. */
export function usePage(canEdit: boolean): Page {
  const named = useSyncExternalStore(subscribe, readPage, () => "overview" as const);
  const page = named === "data" && !canEdit ? "overview" : named;
  useEffect(() => {
    window.scrollTo(0, 0); // newer browsers return a promise, which effects must not
  }, [page]);
  return page;
}

export function Logo() {
  return (
    <span className="flex items-center gap-2.5 font-semibold">
      <svg viewBox="0 0 24 24" className="size-6 shrink-0" aria-hidden="true">
        <rect width="24" height="24" rx="6" className="fill-nav-mark" />
        <path d="M6.5 17v-4M12 17V7M17.5 17v-7" strokeWidth="2.5" strokeLinecap="round" className="stroke-nav" />
      </svg>
      Product Intelligence
    </span>
  );
}

export function Shell({
  page,
  insightCount,
  email,
  onSignedOut,
  children,
}: {
  page: Page;
  insightCount: number;
  /** Null for visitors. */
  email: string | null;
  onSignedOut: () => void;
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <header className="on-nav border-b border-line bg-nav text-nav-ink lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-60 lg:shrink-0 lg:flex-col lg:border-r lg:border-b-0">
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 pt-4 lg:px-5 lg:pt-6">
          <Logo />
          {email && (
            <div className="lg:hidden">
              <SignOut onSignedOut={onSignedOut} />
            </div>
          )}
        </div>
        <nav aria-label="Pages" className="mt-3 overflow-x-auto px-2 pb-2 lg:mt-7 lg:px-3">
          <ul className="flex gap-1 lg:flex-col">
            {(Object.keys(PAGES) as Page[]).filter((name) => email || name !== "data").map((name) => (
              <li key={name} className="shrink-0">
                <a
                  href={`#${name}`}
                  aria-current={page === name ? "page" : undefined}
                  className="flex items-center gap-2.5 rounded-md px-3 py-2 text-sm whitespace-nowrap text-nav-muted hover:text-nav-ink aria-[current=page]:bg-nav-active aria-[current=page]:font-medium aria-[current=page]:text-accent-text"
                >
                  <svg
                    viewBox="0 0 20 20"
                    className="size-4 shrink-0 fill-none stroke-current"
                    strokeWidth="1.6"
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    aria-hidden="true"
                  >
                    <path d={PAGES[name].icon} />
                  </svg>
                  {PAGES[name].title}
                  {name === "insights" && insightCount > 0 && (
                    <span className="ml-auto rounded-full bg-nav-mark px-1.5 text-xs font-semibold text-nav tabular-nums">
                      {insightCount}
                      <span className="sr-only"> found</span>
                    </span>
                  )}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        {email && (
          <div className="mt-auto hidden space-y-3 px-5 pb-6 text-sm lg:block">
            <p className="truncate text-nav-muted" title={email}>
              {email}
            </p>
            <SignOut onSignedOut={onSignedOut} />
          </div>
        )}
      </header>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
