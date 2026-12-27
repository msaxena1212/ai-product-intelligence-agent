"use client";

import { useEffect, useState } from "react";
import { getAccount, SIGNED_OUT, type Account } from "@/lib/api";
import { EmptyNote } from "./card";
import { Dashboard } from "./dashboard";
import { useSignInPage } from "./shell";
import { SignIn } from "./sign-in";

/** Shows everyone the dashboard. The owner signs in at #sign-in to make changes.
 * The API does the real protecting: it refuses changes without a session. */
export function Access() {
  const signingIn = useSignInPage();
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
      window.location.hash = "sign-in";
    };
    window.addEventListener(SIGNED_OUT, onSignedOut);
    return () => window.removeEventListener(SIGNED_OUT, onSignedOut);
  }, []);

  if (account === null && signingIn) {
    return (
      <SignIn
        notice={expired ? "You've been signed out. Sign in again to continue." : null}
        onSignedIn={(signedIn) => {
          setAccount(signedIn);
          window.location.hash = "overview";
        }}
      />
    );
  }
  if (account !== undefined) {
    return (
      <Dashboard
        key={account?.email ?? "visitor"}
        account={account}
        onSignedOut={() => {
          setExpired(false);
          setAccount(null);
          window.location.hash = "overview";
        }}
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
