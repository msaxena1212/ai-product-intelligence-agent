"use client";

import { useState, type FormEvent } from "react";
import { signIn, signOut, type Account } from "@/lib/api";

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
    <main className="mx-auto w-full max-w-sm px-4 py-24">
      <h1 className="text-2xl font-semibold">Product Intelligence</h1>
      <form onSubmit={submit} className="mt-6 rounded-xl border border-line bg-surface p-6">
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
    </main>
  );
}

export function SignOut({ email, onSignedOut }: { email: string; onSignedOut: () => void }) {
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
      <span className="min-w-0 truncate text-muted">{email}</span>
      <button type="button" className="button" onClick={leave}>
        Sign out
      </button>
    </div>
  );
}
