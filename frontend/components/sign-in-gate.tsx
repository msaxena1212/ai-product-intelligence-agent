"use client";

import { useEffect, useState } from "react";
import { getAccount, SIGNED_OUT, type Account } from "@/lib/api";
import { EmptyNote } from "./card";
import { Dashboard } from "./dashboard";
import { SignIn } from "./sign-in";

/** Shows the dashboard to people who are signed in, and the sign-in form to others.
 * The API does the real protecting: it refuses requests without a session. */
export function SignInGate() {
  const [account, setAccount] = useState<Account | null | undefined>(undefined);
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getAccount(controller.signal).then(setAccount, (cause: Error) => {
      if (!controller.signal.aborted) setError(cause.message);
    });
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => {
    const onSignedOut = () => {
      setExpired(true);
      setAccount(null);
    };
    window.addEventListener(SIGNED_OUT, onSignedOut);
    return () => window.removeEventListener(SIGNED_OUT, onSignedOut);
  }, []);

  if (account) {
    return (
      <Dashboard
        email={account.email}
        onSignedOut={() => {
          setExpired(false);
          setAccount(null);
        }}
      />
    );
  }
  if (account === null) {
    return (
      <SignIn
        notice={expired ? "You've been signed out. Sign in again to continue." : null}
        onSignedIn={setAccount}
      />
    );
  }
  return (
    <main className="mx-auto w-full max-w-sm px-4 py-24">
      {error ? (
        <div role="alert" className="rounded-xl border border-line bg-surface p-6 text-center text-sm">
          <p>{error}</p>
          <button
            type="button"
            className="button mt-4"
            onClick={() => {
              setError(null);
              setAttempt((n) => n + 1);
            }}
          >
            Try again
          </button>
        </div>
      ) : (
        <EmptyNote>Loading…</EmptyNote>
      )}
    </main>
  );
}
