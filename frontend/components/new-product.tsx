"use client";

import { useRef, useState, type FormEvent } from "react";
import { createProduct, type Product } from "@/lib/api";

const slugify = (name: string) =>
  name
    .normalize("NFKD")
    .toLowerCase()
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

export function NewProduct({ onCreated }: { onCreated: (product: Product) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const slug = slugify(name);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!slug) {
      setError("Enter a name with at least one letter (a–z) or number.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const product = await createProduct(name.trim(), slug);
      dialog.current?.close();
      setName("");
      onCreated(product);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <button type="button" className="button" onClick={() => dialog.current?.showModal()}>
        New product
      </button>
      <dialog
        ref={dialog}
        aria-labelledby="new-product-title"
        className="m-auto w-full max-w-sm rounded-xl border border-line bg-surface p-6 text-ink backdrop:bg-black/40"
      >
        <form onSubmit={submit}>
          <h2 id="new-product-title" className="text-lg font-semibold">
            New product
          </h2>
          <label className="mt-4 block text-sm">
            Name
            <input
              className="mt-1 w-full rounded-md border border-axis bg-surface px-3 py-2"
              value={name}
              maxLength={255}
              required
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          {error && (
            <p role="alert" className="mt-3 text-sm">
              {error}
            </p>
          )}
          <div className="mt-6 flex justify-end gap-2">
            <button type="button" className="button" onClick={() => dialog.current?.close()}>
              Cancel
            </button>
            <button type="submit" className="button-primary" disabled={saving}>
              {saving ? "Creating…" : "Create product"}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
