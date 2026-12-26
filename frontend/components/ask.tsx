"use client";

import { useEffect, useState } from "react";
import { askQuestion, getAssistantStatus, type Answer, type AssistantStatus } from "@/lib/api";

const EXAMPLES = [
  "What should we fix first?",
  "Which features are used most?",
  "How do platforms compare on activation?",
];

export function Ask({ productId }: { productId: string }) {
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [checks, setChecks] = useState(0);
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const waiting = asked !== null && answer === null && error === null;

  useEffect(() => {
    const controller = new AbortController();
    getAssistantStatus(controller.signal).then(setStatus, (cause: Error) => {
      if (!controller.signal.aborted) {
        setStatus({ ready: false, model: "", reason: cause.message });
      }
    });
    return () => controller.abort();
  }, [checks]);

  useEffect(() => {
    if (!waiting) return;
    const started = Date.now();
    const timer = setInterval(
      () => setSeconds(Math.floor((Date.now() - started) / 1000)),
      1000,
    );
    return () => clearInterval(timer);
  }, [waiting]);

  async function ask(text: string) {
    setAsked(text);
    setSeconds(0);
    setAnswer(null);
    setError(null);
    try {
      setAnswer(await askQuestion(productId, text));
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  return (
    <section aria-label="Ask a question" className="min-w-0 rounded-xl border border-line bg-surface p-5">
      <h2 className="font-semibold">Ask a question</h2>
      <p className="mt-0.5 text-sm text-muted">
        Answers are calculated from this product&apos;s data. An AI model
        {status?.ready ? ` (${status.model})` : ""} on this computer adds a comment, which can be
        wrong.
      </p>

      {status && !status.ready ? (
        <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
          <p>{status.reason}</p>
          <button type="button" className="button" onClick={() => setChecks((n) => n + 1)}>
            Check again
          </button>
        </div>
      ) : (
        <>
          <form
            className="mt-4 flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              ask(question.trim());
            }}
          >
            <input
              aria-label="Your question"
              className="min-w-0 flex-1 rounded-md border border-axis bg-surface px-3 py-1.5 text-sm"
              placeholder="Are new users coming back?"
              maxLength={300}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
            />
            <button
              type="submit"
              className="button-primary"
              disabled={!status || waiting || question.trim().length < 3}
            >
              Ask
            </button>
          </form>
          <div className="mt-3 flex flex-wrap gap-2">
            {EXAMPLES.map((example) => (
              <button
                key={example}
                type="button"
                className="button"
                disabled={!status || waiting}
                onClick={() => {
                  setQuestion(example);
                  ask(example);
                }}
              >
                {example}
              </button>
            ))}
          </div>
        </>
      )}

      {asked && (
        <div className="mt-5 border-t border-line pt-4 text-sm">
          <p className="text-muted">{asked}</p>
          {waiting && (
            <p className="mt-2">
              <span role="status">Working on it. This can take a minute on a small computer.</span>{" "}
              <span className="text-muted tabular-nums">{seconds} s</span>
            </p>
          )}
          <div aria-live="polite">
            {error && <p className="mt-2">✕ {error}</p>}
            {answer && <p className="mt-2 text-base">{answer.answer}</p>}
            {answer?.comment && (
              <p className="mt-2 whitespace-pre-line">
                <span className="text-muted">AI comment:</span> {answer.comment}
              </p>
            )}
            {answer?.withheld && (
              <p className="mt-2 text-muted">
                The AI&apos;s comment was left out because it used a number that isn&apos;t in your data.
              </p>
            )}
          </div>
          {answer && answer.facts.length > 0 && (
            <>
              <p className="mt-4 text-muted">
                Based on these figures, {answer.period}
              </p>
              <dl className="mt-1">
                {answer.facts.map((fact) => (
                  <div
                    key={fact.label}
                    className="grid gap-x-6 border-t border-line py-1.5 first:border-0 sm:grid-cols-2"
                  >
                    <dt>{fact.label}</dt>
                    <dd className="text-muted">{fact.value}</dd>
                  </div>
                ))}
              </dl>
            </>
          )}
        </div>
      )}
    </section>
  );
}
