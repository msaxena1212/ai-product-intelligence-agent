"use client";

import { useState, type ReactNode } from "react";

export type TableData = { columns: string[]; rows: (string | number)[][] };

export function Card({
  title,
  description,
  table,
  className = "",
  children,
}: {
  title: string;
  description: string;
  /** The same numbers as a table, offered as an alternative to the chart. */
  table?: TableData;
  className?: string;
  children: ReactNode;
}) {
  const [showTable, setShowTable] = useState(false);

  return (
    <section
      aria-label={title}
      className={`min-w-0 rounded-xl border border-line bg-surface p-5 ${className}`}
    >
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          <h2 className="font-semibold">{title}</h2>
          <p className="mt-0.5 text-sm text-muted">{description}</p>
        </div>
        {table && table.rows.length > 0 && (
          <button
            type="button"
            className="shrink-0 rounded-md px-2 py-1 text-sm text-muted hover:bg-page hover:text-ink"
            onClick={() => setShowTable((shown) => !shown)}
          >
            {showTable ? "Show chart" : "Show table"}
          </button>
        )}
      </div>
      {showTable && table ? <DataTable {...table} /> : children}
    </section>
  );
}

function DataTable({ columns, rows }: TableData) {
  return (
    <div className="max-h-80 overflow-auto" tabIndex={0}>
      <table className="w-full text-sm tabular-nums">
        <thead className="sticky top-0 bg-surface">
          <tr>
            {columns.map((column, i) => (
              <th
                key={column}
                scope="col"
                className={`py-1.5 font-medium text-muted ${i ? "pl-4 text-right" : "text-left"}`}
              >
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r} className="border-t border-line">
              {row.map((cell, i) => (
                <td
                  key={i}
                  className={`py-1.5 ${i ? "pl-4 text-right" : "text-left"}`}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EmptyNote({ children }: { children: ReactNode }) {
  return <p className="py-8 text-center text-sm text-muted">{children}</p>;
}
