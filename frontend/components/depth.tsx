"use client";

import type { PointerEvent, ReactNode } from "react";
import type { DailyActivity } from "@/lib/api";
import { formatDay, formatNumber } from "@/lib/format";

/** Sets --px and --py on the element: where the mouse is, from -0.5 to 0.5.
 * Touch is left alone, so scrolling on a phone doesn't tilt anything. */
function follow(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== "mouse") return;
  const box = event.currentTarget.getBoundingClientRect();
  event.currentTarget.style.setProperty("--px", String((event.clientX - box.left) / box.width - 0.5));
  event.currentTarget.style.setProperty("--py", String((event.clientY - box.top) / box.height - 0.5));
}

function settle(event: PointerEvent<HTMLElement>) {
  event.currentTarget.style.removeProperty("--px");
  event.currentTarget.style.removeProperty("--py");
}

/** Something that turns towards the mouse. The look is in globals.css. */
export function Tilt({ className, children }: { className: string; children: ReactNode }) {
  return (
    <div className={className} onPointerMove={follow} onPointerLeave={settle}>
      {children}
    </div>
  );
}

const CELL = 40;
const BLOCK = 28;
const TALLEST = 105;

/** The last four weeks as blocks: one row a week, one block a day. The line chart
 * below it has the exact figures, so screen readers skip this. */
export function ActivityBlocks({ days }: { days: DailyActivity[] }) {
  const recent = days.slice(-28);
  const most = Math.max(1, ...recent.map((day) => day.active_users));
  const weeks = Math.ceil(recent.length / 7);
  const blank = weeks * 7 - recent.length; // so the newest day is in the front corner

  return (
    <Tilt className="scene">
      <div className="stage" style={{ width: 7 * CELL, height: 0 }} aria-hidden="true">
        <div className="floor" style={{ width: 7 * CELL + 24, height: weeks * CELL + 24 }} />
        {recent.map((day, i) => {
          const spot = i + blank;
          const week = Math.floor(spot / 7);
          const height = Math.max(3, (day.active_users / most) * TALLEST);
          const depth = (week - (weeks - 1) / 2) * CELL;
          return (
            <div
              key={day.date}
              className={`block3d ${week === weeks - 1 ? "block3d-new" : ""}`}
              title={`${formatDay(day.date)}: ${formatNumber(day.active_users)} active users`}
              style={{
                left: (spot % 7) * CELL + (CELL - BLOCK) / 2,
                width: BLOCK,
                height,
                transform: `translateZ(${depth}px)`,
              }}
            >
              <i style={{ transform: `translateZ(${BLOCK / 2}px)` }} />
              <i style={{ transform: `rotateY(90deg) translateZ(${BLOCK / 2}px)` }} />
              <i style={{ height: BLOCK, top: -BLOCK / 2, transform: "rotateX(90deg)" }} />
            </div>
          );
        })}
      </div>
    </Tilt>
  );
}
