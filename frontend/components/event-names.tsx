"use client";

import { useState, type FormEvent } from "react";
import { saveEventNames, type EventCount, type EventNames, type Product } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { Card } from "./card";

const STEPS: { key: keyof EventNames; label: string; help: string }[] = [
  { key: "signup_event", label: "Signup", help: "Someone creates an account" },
  { key: "activation_event", label: "Activation", help: "They first get value from the product" },
  { key: "usage_event", label: "Feature use", help: "They use a main feature after that" },
];

export const missingEvents = (product: Product, events: EventCount[]) =>
  STEPS.map((step) => product[step.key]).filter(
    (name) => !events.some((event) => event.event_name === name),
  );

export function EventNamesCard({
  product,
  events,
  onSaved,
}: {
  product: Product;
  events: EventCount[];
  onSaved: () => void;
}) {
  const [names, setNames] = useState<EventNames>({
    signup_event: product.signup_event,
    activation_event: product.activation_event,
    usage_event: product.usage_event,
  });
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);
  const changed = STEPS.some((step) => names[step.key] !== product[step.key]);
  const isMissing = (name: string) => !events.some((event) => event.event_name === name);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setState("saving");
    setError(null);
    try {
      await saveEventNames(product.id, names);
      setState("saved");
      onSaved();
    } catch (cause) {
      setState("idle");
      setError((cause as Error).message);
    }
  }

  return (
    <Card
      title="Event names"
      description="Choose which of this product's events mark each step. The funnel, activation, insights and answers use them."
    >
      <form id="event-names" onSubmit={submit}>
        <div className="grid gap-4 sm:grid-cols-3">
          {STEPS.map((step) => (
            <label key={step.key} className="block min-w-0 text-sm">
              <span className="font-medium">{step.label}</span>
              <span className="block text-muted">{step.help}</span>
              <select
                className="button mt-2 w-full"
                value={names[step.key]}
                onChange={(event) => {
                  setNames({ ...names, [step.key]: event.target.value });
                  setState("idle");
                }}
              >
                {isMissing(names[step.key]) && (
                  <option value={names[step.key]}>{names[step.key]} (not in the data)</option>
                )}
                {events.map((event) => (
                  <option key={event.event_name} value={event.event_name}>
                    {event.event_name} ({formatNumber(event.users)} people)
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
          <button type="submit" className="button-primary" disabled={!changed || state === "saving"}>
            {state === "saving" ? "Saving…" : "Save event names"}
          </button>
          <span aria-live="polite">
            {error ? `✕ ${error}` : state === "saved" && !changed ? "✓ Saved" : ""}
          </span>
        </div>
      </form>
    </Card>
  );
}
