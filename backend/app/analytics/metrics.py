"""Deterministic Product Analytics Engine.

Calculates standard SaaS product intelligence metrics:
- DAU, WAU, MAU, and stickiness ratio
- Activation cohorts with attribution windows
- Feature adoption breakdown
- Chronologically ordered conversion funnels
- Day-N cohort retention with immature cohort protection
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Sequence

from app.analytics.events import DEFAULT_EVENTS
from app.schemas.analytics import (
    ActivationMilestone,
    ActivationResponse,
    DailyActivityItem,
    FeatureAdoptionItem,
    FeatureAdoptionResponse,
    FunnelResponse,
    FunnelStepItem,
    OverviewResponse,
    RetentionCohortItem,
    RetentionResponse,
)


class EventProtocol:
    user_id: str
    event_name: str
    event_timestamp: datetime
    feature: str | None
    platform: str | None
    event_metadata: dict[str, Any] | None


def _to_utc_date(dt: datetime) -> date:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).date()
    return dt.astimezone(timezone.utc).date()


def _in_range(day: date, start_date: date | None, end_date: date | None) -> bool:
    return not (
        (start_date and day < start_date) or (end_date and day > end_date)
    )


def compute_overview(
    product_id: str,
    events: Sequence[Any],
    start_date: date | None = None,
    end_date: date | None = None,
) -> OverviewResponse:
    """Compute active users (DAU, WAU, MAU), stickiness ratio, and daily activity trends.

    Totals and the trend cover the selected dates. WAU and MAU always look back
    a full 7 and 30 days, so pass events from before start_date as well.
    """
    if not events:
        return OverviewResponse(
            product_id=product_id,
            dau=0,
            wau=0,
            mau=0,
            stickiness_ratio=0.0,
            total_events=0,
            total_users=0,
            start_date=start_date.isoformat() if start_date else None,
            end_date=end_date.isoformat() if end_date else None,
            activity_trend=[],
        )

    # Filter by date range if provided
    filtered_events = []
    rolling_users: dict[date, set[str]] = defaultdict(set)
    for ev in events:
        ev_date = _to_utc_date(ev.event_timestamp)
        if end_date and ev_date > end_date:
            continue
        rolling_users[ev_date].add(str(ev.user_id))
        if start_date and ev_date < start_date:
            continue
        filtered_events.append((ev_date, str(ev.user_id), ev))

    if not filtered_events:
        return OverviewResponse(
            product_id=product_id,
            dau=0,
            wau=0,
            mau=0,
            stickiness_ratio=0.0,
            total_events=0,
            total_users=0,
            start_date=start_date.isoformat() if start_date else None,
            end_date=end_date.isoformat() if end_date else None,
            activity_trend=[],
        )

    # Sort events chronologically
    filtered_events.sort(key=lambda x: x[0])

    daily_users: dict[date, set[str]] = defaultdict(set)
    daily_events: dict[date, int] = defaultdict(int)
    all_users: set[str] = set()

    for ev_date, uid, _ in filtered_events:
        daily_users[ev_date].add(uid)
        daily_events[ev_date] += 1
        all_users.add(uid)

    sorted_dates = sorted(daily_users.keys())
    earliest_date = sorted_dates[0]
    latest_date = sorted_dates[-1]

    # Daily trend line
    trend: list[DailyActivityItem] = []
    # Fill in all days between earliest and latest
    curr = earliest_date
    while curr <= latest_date:
        users_count = len(daily_users.get(curr, set()))
        evs_count = daily_events.get(curr, 0)
        trend.append(
            DailyActivityItem(
                date=curr.isoformat(),
                active_users=users_count,
                total_events=evs_count,
            )
        )
        curr += timedelta(days=1)

    # DAU is active users on the latest day
    dau = len(daily_users[latest_date])

    # WAU is distinct users in the 7 days ending at latest_date
    wau_start = latest_date - timedelta(days=6)
    wau_users: set[str] = set()
    for d, users in rolling_users.items():
        if wau_start <= d <= latest_date:
            wau_users.update(users)
    wau = len(wau_users)

    # MAU is distinct users in the 30 days ending at latest_date
    mau_start = latest_date - timedelta(days=29)
    mau_users: set[str] = set()
    for d, users in rolling_users.items():
        if mau_start <= d <= latest_date:
            mau_users.update(users)
    mau = len(mau_users)

    # Stickiness ratio: DAU / MAU percentage
    stickiness = round((dau / mau) * 100.0, 2) if mau > 0 else 0.0

    return OverviewResponse(
        product_id=product_id,
        dau=dau,
        wau=wau,
        mau=mau,
        stickiness_ratio=stickiness,
        total_events=len(filtered_events),
        total_users=len(all_users),
        start_date=earliest_date.isoformat(),
        end_date=latest_date.isoformat(),
        activity_trend=trend,
    )


def compute_activation(
    product_id: str,
    events: Sequence[Any],
    signup_event: str = DEFAULT_EVENTS.signup,
    activation_event: str = DEFAULT_EVENTS.activation,
    attribution_window_days: int = 7,
    start_date: date | None = None,
    end_date: date | None = None,
) -> ActivationResponse:
    """Compute activation rate for users who signed up and completed activation within attribution window.

    The dates select users by signup day; their later events still count.
    """
    if not events:
        return ActivationResponse(
            product_id=product_id,
            total_signups=0,
            activated_users=0,
            activation_rate_pct=0.0,
            median_time_to_activation_minutes=None,
            activation_event=activation_event,
            attribution_window_days=attribution_window_days,
            milestones=[],
        )

    # Group user events chronologically
    user_events: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
    for ev in events:
        ts = ev.event_timestamp
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        user_events[str(ev.user_id)].append((ts, ev.event_name))

    for uid in user_events:
        user_events[uid].sort(key=lambda x: x[0])

    signups: dict[str, datetime] = {}
    for uid, ev_list in user_events.items():
        for ts, name in ev_list:
            if name == signup_event:
                if uid not in signups or ts < signups[uid]:
                    signups[uid] = ts

    # If no explicit signup_event exists in data, fall back to each user's first recorded event
    if not signups:
        for uid, ev_list in user_events.items():
            signups[uid] = ev_list[0][0]

    signups = {
        uid: ts
        for uid, ts in signups.items()
        if _in_range(_to_utc_date(ts), start_date, end_date)
    }

    total_signups = len(signups)
    if total_signups == 0:
        return ActivationResponse(
            product_id=product_id,
            total_signups=0,
            activated_users=0,
            activation_rate_pct=0.0,
            median_time_to_activation_minutes=None,
            activation_event=activation_event,
            attribution_window_days=attribution_window_days,
            milestones=[],
        )

    activated_users: set[str] = set()
    activation_delays_minutes: list[float] = []
    window_delta = timedelta(days=attribution_window_days)

    for uid, signup_ts in signups.items():
        for ts, name in user_events[uid]:
            if name == activation_event and ts >= signup_ts:
                if ts <= signup_ts + window_delta:
                    activated_users.add(uid)
                    diff_min = (ts - signup_ts).total_seconds() / 60.0
                    activation_delays_minutes.append(diff_min)
                    break

    activated_count = len(activated_users)
    rate = round((activated_count / total_signups) * 100.0, 2)
    median_time = (
        round(statistics.median(activation_delays_minutes), 1)
        if activation_delays_minutes
        else None
    )

    # Standard milestones
    milestones = [
        ActivationMilestone(
            step_name="Sign Up",
            users_completed=total_signups,
            conversion_pct=100.0,
        ),
        ActivationMilestone(
            step_name=f"Activated ({activation_event})",
            users_completed=activated_count,
            conversion_pct=rate,
        ),
    ]

    return ActivationResponse(
        product_id=product_id,
        total_signups=total_signups,
        activated_users=activated_count,
        activation_rate_pct=rate,
        median_time_to_activation_minutes=median_time,
        activation_event=activation_event,
        attribution_window_days=attribution_window_days,
        milestones=milestones,
    )


def compute_feature_adoption(
    product_id: str,
    events: Sequence[Any],
    start_date: date | None = None,
    end_date: date | None = None,
) -> FeatureAdoptionResponse:
    """Compute unique user adoption and event counts for each feature."""
    if not events:
        return FeatureAdoptionResponse(
            product_id=product_id,
            total_active_users=0,
            features=[],
        )

    filtered_events = []
    active_users: set[str] = set()

    for ev in events:
        ev_date = _to_utc_date(ev.event_timestamp)
        if start_date and ev_date < start_date:
            continue
        if end_date and ev_date > end_date:
            continue
        filtered_events.append(ev)
        active_users.add(str(ev.user_id))

    total_active_users = len(active_users)
    if total_active_users == 0:
        return FeatureAdoptionResponse(
            product_id=product_id,
            total_active_users=0,
            features=[],
        )

    feature_users: dict[str, set[str]] = defaultdict(set)
    feature_events: dict[str, int] = defaultdict(int)

    for ev in filtered_events:
        feat = ev.feature or ev.event_name or "general"
        uid = str(ev.user_id)
        feature_users[feat].add(uid)
        feature_events[feat] += 1

    features_list: list[FeatureAdoptionItem] = []
    for feat, users in feature_users.items():
        unique_cnt = len(users)
        ev_cnt = feature_events[feat]
        adoption_pct = round((unique_cnt / total_active_users) * 100.0, 2)
        features_list.append(
            FeatureAdoptionItem(
                feature_name=feat,
                unique_users=unique_cnt,
                total_events=ev_cnt,
                adoption_pct=adoption_pct,
                adoption_rate_pct=adoption_pct,
            )
        )

    features_list.sort(key=lambda x: (x.unique_users, x.total_events), reverse=True)

    return FeatureAdoptionResponse(
        product_id=product_id,
        total_active_users=total_active_users,
        features=features_list,
    )


def compute_funnel(
    product_id: str,
    events: Sequence[Any],
    steps: list[str] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> FunnelResponse:
    """Compute chronologically ordered multi-step conversion funnel.
    
    A user qualifies for step i only if they completed step i-1 at or before step i's timestamp.
    The dates select users by the day they entered the funnel.
    """
    if not steps:
        steps = list(DEFAULT_EVENTS)

    if not events:
        empty_steps = [
            FunnelStepItem(
                step_order=idx + 1,
                step_name=step,
                user_count=0,
                conversion_from_prev_pct=0.0,
                overall_conversion_pct=0.0,
                drop_off_pct=0.0,
            )
            for idx, step in enumerate(steps)
        ]
        return FunnelResponse(
            product_id=product_id,
            total_entered=0,
            total_completed=0,
            overall_conversion_pct=0.0,
            steps=empty_steps,
        )

    # Group events by user with timestamps
    user_events: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
    for ev in events:
        ts = ev.event_timestamp
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        user_events[str(ev.user_id)].append((ts, ev.event_name))

    for uid in user_events:
        user_events[uid].sort(key=lambda x: x[0])

    step_users_count = [0] * len(steps)

    for uid, ev_list in user_events.items():
        step_idx = 0
        last_step_ts = datetime.min.replace(tzinfo=timezone.utc)

        for ts, name in ev_list:
            if step_idx < len(steps) and name == steps[step_idx] and ts >= last_step_ts:
                if step_idx == 0 and not _in_range(
                    _to_utc_date(ts), start_date, end_date
                ):
                    break
                step_users_count[step_idx] += 1
                last_step_ts = ts
                step_idx += 1
                if step_idx == len(steps):
                    break

    total_entered = step_users_count[0] if step_users_count else 0
    total_completed = step_users_count[-1] if step_users_count else 0
    overall_pct = (
        round((total_completed / total_entered) * 100.0, 2)
        if total_entered > 0
        else 0.0
    )

    funnel_steps: list[FunnelStepItem] = []
    for idx, step_name in enumerate(steps):
        cnt = step_users_count[idx]
        if idx == 0:
            conv_prev = 100.0 if cnt > 0 else 0.0
            drop_off = 0.0
        else:
            prev_cnt = step_users_count[idx - 1]
            conv_prev = round((cnt / prev_cnt) * 100.0, 2) if prev_cnt > 0 else 0.0
            drop_off = round(100.0 - conv_prev, 2)

        overall_step_conv = (
            round((cnt / total_entered) * 100.0, 2) if total_entered > 0 else 0.0
        )

        funnel_steps.append(
            FunnelStepItem(
                step_order=idx + 1,
                step_name=step_name,
                user_count=cnt,
                conversion_from_prev_pct=conv_prev,
                overall_conversion_pct=overall_step_conv,
                drop_off_pct=drop_off,
            )
        )

    return FunnelResponse(
        product_id=product_id,
        total_entered=total_entered,
        total_completed=total_completed,
        overall_conversion_pct=overall_pct,
        steps=funnel_steps,
    )


def compute_retention(
    product_id: str,
    events: Sequence[Any],
    retention_days: list[int] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> RetentionResponse:
    """Compute Day-N cohort retention matrix with protection for immature cohorts.

    The dates select cohorts by the day users were first seen.
    """
    if retention_days is None:
        retention_days = [1, 3, 7, 14, 30]

    if not events:
        return RetentionResponse(
            product_id=product_id,
            cohort_period="day",
            average_retention={f"day_{d}": None for d in retention_days},
            cohorts=[],
        )

    # Determine user first seen date (cohort birth) and all active dates
    user_first_date: dict[str, date] = {}
    user_active_dates: dict[str, set[date]] = defaultdict(set)
    all_dates: set[date] = set()

    for ev in events:
        d = _to_utc_date(ev.event_timestamp)
        uid = str(ev.user_id)
        all_dates.add(d)
        user_active_dates[uid].add(d)
        if uid not in user_first_date or d < user_first_date[uid]:
            user_first_date[uid] = d

    if not all_dates:
        return RetentionResponse(
            product_id=product_id,
            cohort_period="day",
            average_retention={f"day_{d}": None for d in retention_days},
            cohorts=[],
        )

    max_dataset_date = max(all_dates)

    # Group users by birth date
    cohort_users: dict[date, list[str]] = defaultdict(list)
    for uid, birth_date in user_first_date.items():
        cohort_users[birth_date].append(uid)

    cohort_items: list[RetentionCohortItem] = []
    retention_sums: dict[int, float] = defaultdict(float)
    retention_counts: dict[int, int] = defaultdict(int)

    for cohort_date in sorted(cohort_users.keys()):
        if not _in_range(cohort_date, start_date, end_date):
            continue
        users = cohort_users[cohort_date]
        cohort_size = len(users)
        day_retention_dict: dict[str, float | None] = {}

        for n in retention_days:
            target_date = cohort_date + timedelta(days=n)
            # If target date is in the future relative to the data, cohort is immature
            if target_date > max_dataset_date:
                day_retention_dict[f"day_{n}"] = None
            else:
                retained_count = sum(
                    1 for uid in users if target_date in user_active_dates[uid]
                )
                rate = (
                    round((retained_count / cohort_size) * 100.0, 2)
                    if cohort_size > 0
                    else 0.0
                )
                day_retention_dict[f"day_{n}"] = rate
                retention_sums[n] += rate
                retention_counts[n] += 1

        cohort_items.append(
            RetentionCohortItem(
                cohort_date=cohort_date.isoformat(),
                cohort_size=cohort_size,
                retention_by_day=day_retention_dict,
            )
        )

    avg_retention: dict[str, float | None] = {}
    for n in retention_days:
        if retention_counts[n] > 0:
            avg_retention[f"day_{n}"] = round(
                retention_sums[n] / retention_counts[n], 2
            )
        else:
            avg_retention[f"day_{n}"] = None

    return RetentionResponse(
        product_id=product_id,
        cohort_period="day",
        average_retention=avg_retention,
        cohorts=cohort_items,
    )
