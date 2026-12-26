"""Rule-based insights: find problems in a product's events, with the numbers.

Every rule needs enough users and a big enough difference before it reports
anything, and comparisons must also be unlikely to be chance. A rule that can't
run is reported as skipped, so "nothing found" is never confused with
"not checked".

Rules about new users only include people whose first week is fully covered by
the data. Otherwise recent signups would look worse than they are.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Sequence

from app.analytics.metrics import _to_utc_date
from app.schemas.analytics import (
    InsightEvidence,
    InsightGroup,
    InsightItem,
    InsightRecommendation,
    InsightsResponse,
    SkippedCheck,
)

# Bump when a rule changes, so saved insights are replaced.
RULES_VERSION = 1

SIGNUP = "signup_completed"
ACTIVATION = "project_created"
USAGE = "feature_used"
STEP_TEXT = {
    SIGNUP: "signing up",
    ACTIVATION: "creating a project",
    USAGE: "using a feature",
}
STEP_VERB = {ACTIVATION: "create a project", USAGE: "use a feature"}
STEP_LABEL = {
    SIGNUP: "Signed up",
    ACTIVATION: "Created a project",
    USAGE: "Used a feature",
}
PLATFORM_LABEL = {"android": "Android", "ios": "iOS", "web": "Web"}

WINDOW_DAYS = 7  # time each new user gets to act
LOOKBACK_DAYS = 90  # signups used by the funnel and platform rules
TREND_DAYS = 14  # length of each period being compared; whole weeks
MIN_USERS = 30  # per group
MAX_P_VALUE = 0.01
FUNNEL_DROP_PCT = 40.0
FUNNEL_DROP_HIGH_PCT = 60.0
GAP_POINTS = 10.0
GAP_HIGH_POINTS = 20.0
WEEKLY_DROP_PCT = 20.0
WEEKLY_DROP_HIGH_PCT = 40.0


class Skip(Exception):
    """The data can't support this check. The message says why."""


@dataclass
class NewUser:
    day: date
    platform: str | None
    activated: bool
    used_feature: bool
    returned: bool


@dataclass
class Dataset:
    first_day: date
    last_day: date
    event_names: set[str]
    daily_users: dict[date, set[str]]
    new_users: list[NewUser]  # only those with a complete first week

    def require_events(self, *names: str) -> None:
        missing = [name for name in names if name not in self.event_names]
        if missing:
            raise Skip(f"No {' or '.join(missing)} events in the data.")


def _pct(count: int, total: int) -> float:
    return round(100.0 * count / total, 2) if total else 0.0


def _p_value(count_a: int, total_a: int, count_b: int, total_b: int) -> float:
    """Two-sided p-value for a difference between two shares."""
    pooled = (count_a + count_b) / (total_a + total_b)
    error = math.sqrt(pooled * (1 - pooled) * (1 / total_a + 1 / total_b))
    if error == 0:
        return 1.0
    return math.erfc(abs(count_a / total_a - count_b / total_b) / error / math.sqrt(2))


def _day(day: date) -> str:
    return f"{day:%b} {day.day}"


def _group(label: str, count: int, total: int) -> InsightGroup:
    return InsightGroup(label=label, count=count, total=total, pct=_pct(count, total))


def _prepare(events: Sequence[Any]) -> Dataset:
    by_user: dict[str, list[tuple[datetime, str, str | None]]] = defaultdict(list)
    daily_users: dict[date, set[str]] = defaultdict(set)
    names: set[str] = set()
    for event in events:
        ts = event.event_timestamp
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        by_user[str(event.user_id)].append((ts, event.event_name, event.platform))
        daily_users[_to_utc_date(ts)].add(str(event.user_id))
        names.add(event.event_name)

    last_day = max(daily_users)
    window = timedelta(days=WINDOW_DAYS)
    new_users = []
    for history in by_user.values():
        history.sort(key=lambda item: item[0])
        signup = next((item for item in history if item[1] == SIGNUP), None)
        if signup is None:
            continue
        signup_ts, _, platform = signup
        day = _to_utc_date(signup_ts)
        # The last day may be incomplete, so the first week must end before it.
        if day + window >= last_day:
            continue

        activated_at = next(
            (
                ts
                for ts, name, _ in history
                if name == ACTIVATION and signup_ts <= ts <= signup_ts + window
            ),
            None,
        )
        new_users.append(
            NewUser(
                day=day,
                platform=platform.strip().lower() or None if platform else None,
                activated=activated_at is not None,
                used_feature=activated_at is not None
                and any(
                    name == USAGE and activated_at <= ts <= signup_ts + window
                    for ts, name, _ in history
                ),
                returned=any(
                    day < _to_utc_date(ts) <= day + window for ts, _, _ in history
                ),
            )
        )

    return Dataset(min(daily_users), last_day, names, daily_users, new_users)


def _recent_new_users(data: Dataset) -> list[NewUser]:
    newest = data.last_day - timedelta(days=WINDOW_DAYS + 1)
    users = [u for u in data.new_users if u.day > newest - timedelta(days=LOOKBACK_DAYS)]
    if len(users) < MIN_USERS:
        raise Skip(
            f"Needs {MIN_USERS} new users with a complete first week; "
            f"there are {len(users)}."
        )
    return users


def _signup_period(users: list[NewUser]) -> dict[str, str]:
    return {
        "start_date": min(u.day for u in users).isoformat(),
        "end_date": max(u.day for u in users).isoformat(),
    }


def _funnel_drop(data: Dataset) -> InsightItem | None:
    data.require_events(SIGNUP, ACTIVATION, USAGE)
    users = _recent_new_users(data)
    counts = [
        (SIGNUP, len(users)),
        (ACTIVATION, sum(u.activated for u in users)),
        (USAGE, sum(u.used_feature for u in users)),
    ]
    drops = [
        (100.0 - _pct(after, before), step, before, next_step, after)
        for (step, before), (next_step, after) in zip(counts, counts[1:])
        if before >= MIN_USERS
    ]
    drop, step, before, next_step, after = max(drops, key=lambda d: d[0])
    if drop < FUNNEL_DROP_PCT:
        return None

    return InsightItem(
        insight_type="funnel_drop_off",
        severity="high" if drop >= FUNNEL_DROP_HIGH_PCT else "medium",
        title=f"{drop:.0f}% of new users stop after {STEP_TEXT[step]}",
        description=(
            f"{before - after:,} of {before:,} people didn't go on to "
            f"{STEP_VERB[next_step]} "
            f"within {WINDOW_DAYS} days of signing up. "
            "This is the biggest loss between steps."
        ),
        evidence=InsightEvidence(
            measure=f"New users reaching each step within {WINDOW_DAYS} days of signing up",
            groups=[_group(STEP_LABEL[name], n, len(users)) for name, n in counts],
            **_signup_period(users),
        ),
        recommendation=InsightRecommendation(
            title=f"Make {STEP_TEXT[next_step]} the obvious next step",
            description=(
                f"Go through the product as a new user from {STEP_TEXT[step]} to "
                f"{STEP_TEXT[next_step]}, and remove anything that isn't needed. "
                "Ask a few people who stopped there why they did."
            ),
            success_metric=(
                f"Share of new users {STEP_TEXT[next_step]} within {WINDOW_DAYS} days"
            ),
        ),
    )


def _platform_gap(data: Dataset) -> list[InsightItem]:
    data.require_events(SIGNUP, ACTIVATION)
    users = [u for u in _recent_new_users(data) if u.platform]
    totals: dict[str, int] = defaultdict(int)
    activated: dict[str, int] = defaultdict(int)
    for user in users:
        totals[user.platform] += 1
        activated[user.platform] += user.activated

    all_total, all_activated = len(users), sum(activated.values())
    testable = [
        name
        for name, total in totals.items()
        if total >= MIN_USERS and all_total - total >= MIN_USERS
    ]
    if not testable:
        raise Skip(f"Needs two platforms with at least {MIN_USERS} new users each.")

    found = []
    for name in testable:
        count, total = activated[name], totals[name]
        other_count, other_total = all_activated - count, all_total - total
        gap = _pct(other_count, other_total) - _pct(count, total)
        p_value = _p_value(count, total, other_count, other_total)
        # Several platforms are tested, so each needs stronger evidence.
        if gap < GAP_POINTS or p_value > MAX_P_VALUE / len(testable):
            continue
        label = PLATFORM_LABEL.get(name, name)
        extra = round(total * other_count / other_total) - count
        found.append(
            InsightItem(
                insight_type="platform_activation_gap",
                severity="high" if gap >= GAP_HIGH_POINTS else "medium",
                title=f"New {label} users activate less often",
                description=(
                    f"{_pct(count, total):.0f}% created a project within "
                    f"{WINDOW_DAYS} days, against {_pct(other_count, other_total):.0f}% "
                    f"on other platforms. At the same rate, about {extra:,} more "
                    f"{label} users would have activated."
                ),
                evidence=InsightEvidence(
                    measure=f"New users who created a project within {WINDOW_DAYS} days",
                    groups=[
                        _group(PLATFORM_LABEL.get(p, p), activated[p], totals[p])
                        for p in sorted(totals, key=lambda p: -totals[p])
                    ],
                    p_value=p_value,
                    **_signup_period(users),
                ),
                recommendation=InsightRecommendation(
                    title=f"Test signing up and creating a project on {label}",
                    description=(
                        f"Do it on a real {label} device and note where it is slower "
                        "or different from the other platforms. Check crash and error "
                        "reports for the same screens."
                    ),
                    success_metric=f"{label} activation rate within {WINDOW_DAYS} days",
                ),
            )
        )
    return found


def _new_user_trend(
    data: Dataset,
    has_done: Callable[[NewUser], bool],
    *,
    insight_type: str,
    title: str,
    action: str,
    recommendation: InsightRecommendation,
) -> InsightItem | None:
    """Compare the last two weeks of signups with the two weeks before."""
    newest = data.last_day - timedelta(days=WINDOW_DAYS + 1)
    split = newest - timedelta(days=TREND_DAYS)
    oldest = split - timedelta(days=TREND_DAYS)
    if oldest + timedelta(days=1) < data.first_day:
        raise Skip(
            f"Needs {2 * TREND_DAYS + WINDOW_DAYS + 1} days of data to compare periods."
        )
    recent = [u for u in data.new_users if u.day > split]
    earlier = [u for u in data.new_users if oldest < u.day <= split]
    if min(len(recent), len(earlier)) < MIN_USERS:
        raise Skip(
            f"Needs {MIN_USERS} new users in each two-week period; "
            f"there are {len(earlier)} and {len(recent)}."
        )

    now, before = sum(map(has_done, recent)), sum(map(has_done, earlier))
    fall = _pct(before, len(earlier)) - _pct(now, len(recent))
    p_value = _p_value(now, len(recent), before, len(earlier))
    if fall < GAP_POINTS or p_value > MAX_P_VALUE:
        return None

    def period(start: date, end: date) -> str:
        return f"Signed up {_day(start + timedelta(days=1))} – {_day(end)}"

    return InsightItem(
        insight_type=insight_type,
        severity="high" if fall >= GAP_HIGH_POINTS else "medium",
        title=title,
        description=(
            f"{_pct(now, len(recent)):.0f}% of recent signups {action}, down from "
            f"{_pct(before, len(earlier)):.0f}% in the two weeks before."
        ),
        evidence=InsightEvidence(
            measure=f"New users who {action}",
            groups=[
                _group(period(oldest, split), before, len(earlier)),
                _group(period(split, newest), now, len(recent)),
            ],
            p_value=p_value,
            start_date=(oldest + timedelta(days=1)).isoformat(),
            end_date=newest.isoformat(),
        ),
        recommendation=recommendation,
    )


def _activation_drop(data: Dataset) -> InsightItem | None:
    data.require_events(SIGNUP, ACTIVATION)
    return _new_user_trend(
        data,
        lambda user: user.activated,
        insight_type="activation_drop",
        title="Activation is falling",
        action=f"created a project within {WINDOW_DAYS} days",
        recommendation=InsightRecommendation(
            title="Look at what changed for new users",
            description=(
                "List the releases, campaigns and signup sources that changed "
                "between the two periods, and check whether one source of new "
                "users accounts for the fall."
            ),
            success_metric=f"Activation rate within {WINDOW_DAYS} days",
        ),
    )


def _retention_drop(data: Dataset) -> InsightItem | None:
    data.require_events(SIGNUP)
    return _new_user_trend(
        data,
        lambda user: user.returned,
        insight_type="retention_drop",
        title="Fewer new users are coming back",
        action=f"came back on another day within {WINDOW_DAYS} days",
        recommendation=InsightRecommendation(
            title="Find out why new users don't return",
            description=(
                "Compare what returning and non-returning users did on their first "
                "day, then talk to a few who left."
            ),
            success_metric=f"Share of new users returning within {WINDOW_DAYS} days",
        ),
    )


def _weekly_users_drop(data: Dataset) -> InsightItem | None:
    if (data.last_day - data.first_day).days < 13:
        raise Skip("Needs 14 days of data to compare two weeks.")

    def active(end: date) -> int:
        days = (end - timedelta(days=i) for i in range(7))
        return len(set().union(*(data.daily_users.get(day, set()) for day in days)))

    previous_end = data.last_day - timedelta(days=7)
    now, before = active(data.last_day), active(previous_end)
    if before < MIN_USERS:
        raise Skip(f"Needs {MIN_USERS} active users in a week; there were {before}.")
    drop = 100.0 * (before - now) / before
    # Same idea as the tests above, for two counts instead of two shares.
    p_value = math.erfc(abs(before - now) / math.sqrt(2 * (before + now)))
    if drop < WEEKLY_DROP_PCT or p_value > MAX_P_VALUE:
        return None

    def week(end: date) -> str:
        return f"{_day(end - timedelta(days=6))} – {_day(end)}"

    return InsightItem(
        insight_type="weekly_users_drop",
        severity="high" if drop >= WEEKLY_DROP_HIGH_PCT else "medium",
        title=f"Weekly active users fell {drop:.0f}%",
        description=(
            f"{now:,} people were active in the latest week, down from {before:,} "
            "the week before."
        ),
        evidence=InsightEvidence(
            measure="People with at least one event in the week",
            groups=[
                InsightGroup(label=week(previous_end), count=before),
                InsightGroup(label=week(data.last_day), count=now),
            ],
            p_value=p_value,
            start_date=(previous_end - timedelta(days=6)).isoformat(),
            end_date=data.last_day.isoformat(),
        ),
        recommendation=InsightRecommendation(
            title="Check tracking first, then what changed",
            description=(
                "Confirm that events are still being recorded on every platform and "
                "that the last import was complete. Then look for an outage, a "
                "release or a holiday in the latest week."
            ),
            success_metric="Weekly active users",
        ),
    )


CHECKS: dict[str, Callable[[Dataset], Any]] = {
    "Weekly active users": _weekly_users_drop,
    "Activation by platform": _platform_gap,
    "Funnel drop-off": _funnel_drop,
    "Activation over time": _activation_drop,
    "New-user retention over time": _retention_drop,
}
INSIGHT_TYPES = (
    "weekly_users_drop",
    "platform_activation_gap",
    "funnel_drop_off",
    "activation_drop",
    "retention_drop",
)


def compute_insights(product_id: str, events: Sequence[Any]) -> InsightsResponse:
    """Run every check on all of a product's events, most serious first."""
    insights: list[InsightItem] = []
    skipped: list[SkippedCheck] = []
    data = _prepare(events) if events else None
    for name, check in CHECKS.items():
        try:
            if data is None:
                raise Skip("No events yet.")
            result = check(data)
        except Skip as reason:
            skipped.append(SkippedCheck(check=name, reason=str(reason)))
            continue
        if result:
            insights.extend(result if isinstance(result, list) else [result])

    insights.sort(key=lambda insight: insight.severity != "high")  # stable
    return InsightsResponse(
        product_id=product_id,
        checks_run=len(CHECKS) - len(skipped),
        skipped=skipped,
        insights=insights,
    )
