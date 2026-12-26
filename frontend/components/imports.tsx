"use client";

import { useRef, useState } from "react";
import { uploadCsv, type IngestionJob } from "@/lib/api";
import { formatDay, formatNumber } from "@/lib/format";
import { Card, EmptyNote } from "./card";

const STATUS: Record<string, string> = {
  completed: "✓ Imported",
  completed_with_errors: "⚠ Some rows rejected",
  failed: "✕ No rows imported",
};

export function Imports({
  productId,
  jobs,
  onImported,
}: {
  productId: string;
  jobs: IngestionJob[];
  onImported: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<IngestionJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File) {
    setUploading(true);
    setResult(null);
    setError(null);
    try {
      setResult(await uploadCsv(productId, file));
      onImported();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setUploading(false);
      if (input.current) input.current.value = ""; // allow the same file again
    }
  }

  const rejected = result?.error_summary?.errors ?? [];

  return (
    <Card
      title="Import events"
      description="CSV with user_id, event_name and event_timestamp. Optional: event_id, platform, feature, metadata."
    >
      <input
        ref={input}
        type="file"
        accept=".csv,text/csv"
        className="sr-only"
        tabIndex={-1}
        aria-label="CSV file"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) upload(file);
        }}
      />
      <button
        type="button"
        className="button-primary"
        disabled={uploading}
        onClick={() => input.current?.click()}
      >
        {uploading ? "Importing…" : "Choose CSV file"}
      </button>

      <div aria-live="polite" className="text-sm">
        {error && <p className="mt-3">✕ {error}</p>}
        {result && (
          <div className="mt-3">
            <p>
              Imported {formatNumber(result.accepted_rows)} of{" "}
              {formatNumber(result.total_rows)} rows from {result.filename}.
            </p>
            {rejected.length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-muted">
                {rejected.slice(0, 5).map((item, i) => (
                  <li key={i}>
                    {item.row ? `Row ${item.row}: ` : ""}
                    {item.error}
                  </li>
                ))}
                {result.rejected_rows > 5 && (
                  <li>and {formatNumber(result.rejected_rows - 5)} more</li>
                )}
              </ul>
            )}
          </div>
        )}
      </div>

      <h3 className="mt-6 text-sm font-medium">Recent imports</h3>
      {jobs.length === 0 ? (
        <EmptyNote>No files imported yet.</EmptyNote>
      ) : (
        <ul className="mt-1 text-sm">
          {jobs.slice(0, 5).map((job) => (
            <li
              key={job.id}
              className="flex flex-wrap justify-between gap-x-4 border-t border-line py-2 first:border-0"
            >
              <span className="min-w-0 truncate">{job.filename}</span>
              <span className="text-muted">
                {STATUS[job.status] ?? job.status} · {formatNumber(job.accepted_rows)} rows ·{" "}
                {formatDay(job.created_at.slice(0, 10))}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
