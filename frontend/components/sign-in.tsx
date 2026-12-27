"use client";

import { useState, type FormEvent } from "react";
import { signIn, signOut, type Account } from "@/lib/api";
import { Logo } from "./shell";

export function SignIn({
  notice,
  onSignedIn,
}: {
  notice: string | null;
  onSignedIn: (account: Account) => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await signIn(email, password));
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  const field = "mt-1 w-full rounded-md border border-axis bg-surface px-3 py-2";
  return (
    <main className="grid min-h-screen place-items-center bg-page px-4 py-12">
      <div className="w-full max-w-sm">
        <h1 className="flex justify-center text-xl">
          <Logo />
        </h1>
        <form onSubmit={submit} className="panel mt-6 p-6">
          <h2 className="text-lg font-semibold">Sign in</h2>
          {notice && <p className="mt-2 text-sm text-muted">{notice}</p>}
          <label className="mt-4 block text-sm">
            Email
            <input
              className={field}
              type="email"
              autoComplete="username"
              maxLength={255}
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="mt-4 block text-sm">
            Password
            <input
              className={field}
              type="password"
              autoComplete="current-password"
              maxLength={256}
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error && (
            <p role="alert" className="mt-3 text-sm">
              ✕ {error}
            </p>
          )}
          <button type="submit" className="button-primary mt-6 w-full" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <a href="#overview" className="mt-4 block text-center text-sm text-accent-text hover:underline">
          Back to the dashboard
        </a>
      </div>
    </main>
  );
}

export function SignOut({ onSignedOut }: { onSignedOut: () => void }) {
  const [error, setError] = useState<string | null>(null);

  async function leave() {
    setError(null);
    try {
      await signOut();
      onSignedOut();
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  return (
    <div className="flex min-w-0 flex-wrap items-center gap-3 text-sm">
      {error && <span role="alert">✕ {error}</span>}
      <button
        type="button"
        className="cursor-pointer rounded-md border border-nav-line px-3 py-1.5 text-nav-ink hover:bg-nav-active"
        onClick={leave}
      >
        Sign out
      </button>
    </div>
  );
}
