"use client";

import { useEffect, useRef, useState, type PointerEvent } from "react";
import type { DailyActivity } from "@/lib/api";
import { formatDay, formatNumber } from "@/lib/format";

const HEIGHT = 260;
const MARGIN = { top: 16, right: 36, bottom: 28, left: 40 };

function niceTicks(max: number): number[] {
  const rough = Math.max(max, 1) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = Math.max(
    1,
    [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough) ?? rough,
  );
  const count = Math.ceil(Math.max(max, 1) / step);
  return Array.from({ length: count + 1 }, (_, i) => i * step);
}

export function ActivityChart({ data }: { data: DailyActivity[] }) {
  const container = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const observer = new ResizeObserver(([entry]) =>
      setWidth(entry.contentRect.width),
    );
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);

  const last = data.length - 1;
  const plotWidth = Math.max(width - MARGIN.left - MARGIN.right, 1);
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const ticks = niceTicks(Math.max(...data.map((d) => d.active_users)));
  const top = ticks[ticks.length - 1];
  const x = (i: number) =>
    MARGIN.left + (last ? (i / last) * plotWidth : plotWidth / 2);
  const y = (value: number) =>
    MARGIN.top + plotHeight - (value / top) * plotHeight;

  const line = data
    .map((d, i) => `${i ? "L" : "M"}${x(i)},${y(d.active_users)}`)
    .join("");
  const area = `${line}L${x(last)},${y(0)}L${x(0)},${y(0)}Z`;

  const labelCount = Math.min(data.length, Math.max(2, Math.floor(plotWidth / 90)));
  const labels = [
    ...new Set(
      Array.from({ length: labelCount }, (_, i) =>
        labelCount > 1 ? Math.round((i / (labelCount - 1)) * last) : 0,
      ),
    ),
  ];

  // The data can shrink while a point is selected.
  const index = active === null ? null : Math.min(active, last);
  const point = index === null ? null : data[index];

  function onPointerMove(event: PointerEvent<SVGSVGElement>) {
    const left = event.currentTarget.getBoundingClientRect().left;
    const ratio = (event.clientX - left - MARGIN.left) / plotWidth;
    setActive(Math.round(Math.min(Math.max(ratio, 0), 1) * last));
  }

  return (
    <div ref={container} className="relative" style={{ height: HEIGHT }}>
      {width > 0 && (
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          tabIndex={0}
          aria-label={`Daily active users from ${formatDay(data[0].date)} to ${formatDay(data[last].date)}. Latest: ${data[last].active_users}. Use the arrow keys to read each day.`}
          onPointerMove={onPointerMove}
          onPointerLeave={() => setActive(null)}
          onFocus={() => setActive((i) => i ?? last)}
          onBlur={() => setActive(null)}
          onKeyDown={(event) => {
            const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
            if (!step) return;
            event.preventDefault();
            setActive((i) => Math.min(Math.max((i ?? last) + step, 0), last));
          }}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line
                x1={MARGIN.left}
                x2={width - MARGIN.right}
                y1={y(tick)}
                y2={y(tick)}
                className={tick ? "stroke-grid" : "stroke-axis"}
              />
              <text
                x={MARGIN.left - 8}
                y={y(tick)}
                dy="0.32em"
                textAnchor="end"
                className="fill-muted text-xs tabular-nums"
              >
                {formatNumber(tick)}
              </text>
            </g>
          ))}
          {labels.map((i) => (
            <text
              key={i}
              x={x(i)}
              y={HEIGHT - 8}
              textAnchor="middle"
              className="fill-muted text-xs"
            >
              {formatDay(data[i].date)}
            </text>
          ))}
          <path d={area} className="fill-series" fillOpacity={0.1} />
          <path
            d={line}
            fill="none"
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
            className="stroke-series"
          />
          {index !== null && (
            <line
              x1={x(index)}
              x2={x(index)}
              y1={MARGIN.top}
              y2={y(0)}
              className="stroke-axis"
            />
          )}
          <circle
            cx={x(index ?? last)}
            cy={y(data[index ?? last].active_users)}
            r={5}
            strokeWidth={2}
            className="fill-series stroke-surface"
          />
          {index === null && (
            <text
              x={x(last) + 10}
              y={y(data[last].active_users)}
              dy="0.32em"
              className="fill-ink text-xs font-semibold"
            >
              {formatNumber(data[last].active_users)}
            </text>
          )}
        </svg>
      )}
      {point && index !== null && (
        <div
          role="status"
          className="pointer-events-none absolute top-0 z-10 rounded-lg border border-line bg-surface px-3 py-2 text-sm whitespace-nowrap shadow-md"
          style={
            x(index) > width / 2
              ? { right: width - x(index) + 12 }
              : { left: x(index) + 12 }
          }
        >
          <div className="text-muted">{formatDay(point.date, true)}</div>
          <div>
            <strong>{formatNumber(point.active_users)}</strong>{" "}
            <span className="text-muted">active users</span>
          </div>
          <div>
            <strong>{formatNumber(point.total_events)}</strong>{" "}
            <span className="text-muted">events</span>
          </div>
        </div>
      )}
    </div>
  );
}
