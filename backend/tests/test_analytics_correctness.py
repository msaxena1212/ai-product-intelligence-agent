"""Unit tests for deterministic product analytics calculations.

Tests verify DAU/WAU/MAU, activation cohorts, feature adoption,
chronological funnels, Day-N retention, and edge cases against hand-calculated fixtures.
"""

from datetime import date, datetime, timezone
from types import SimpleNamespace
import pytest

from app.analytics.metrics import (
    compute_activation,
    compute_feature_adoption,
    compute_funnel,
    compute_overview,
    compute_retention,
)


def _ev(user_id: str, event_name: str, ts_str: str, feature: str = None):
    # e.g. "2026-10-01T10:00:00Z"
    normalized = ts_str[:-1] + "+00:00" if ts_str.endswith("Z") else ts_str
    dt = datetime.fromisoformat(normalized).astimezone(timezone.utc)
    return SimpleNamespace(
        user_id=user_id,
        event_name=event_name,
        event_timestamp=dt,
        feature=feature,
        platform="web",
        event_metadata=None,
    )


class TestOverviewMetrics:
    def test_empty_events_returns_zeros(self):
        res = compute_overview("prod-1", [])
        assert res.dau == 0
        assert res.wau == 0
        assert res.mau == 0
        assert res.stickiness_ratio == 0.0
        assert res.total_events == 0
        assert res.total_users == 0
        assert res.activity_trend == []

    def test_single_user_single_event(self):
        events = [_ev("u1", "click", "2026-10-10T12:00:00Z")]
        res = compute_overview("prod-1", events)
        assert res.dau == 1
        assert res.wau == 1
        assert res.mau == 1
        assert res.stickiness_ratio == 100.0
        assert res.total_events == 1
        assert res.total_users == 1
        assert len(res.activity_trend) == 1
        assert res.activity_trend[0].date == "2026-10-10"
        assert res.activity_trend[0].active_users == 1

    def test_multi_day_activity_and_stickiness(self):
        events = [
            # Day 1: u1, u2
            _ev("u1", "click", "2026-10-01T10:00:00Z"),
            _ev("u2", "click", "2026-10-01T11:00:00Z"),
            # Day 2: u2, u3
            _ev("u2", "click", "2026-10-02T10:00:00Z"),
            _ev("u3", "click", "2026-10-02T12:00:00Z"),
            # Day 3: u3
            _ev("u3", "click", "2026-10-03T09:00:00Z"),
        ]
        res = compute_overview("prod-1", events)
        # Latest day is 2026-10-03 with 1 active user (u3)
        assert res.dau == 1
        # Rolling 7 days includes all 3 days -> u1, u2, u3 = 3 users
        assert res.wau == 3
        assert res.mau == 3
        # Stickiness = 1/3 * 100 = 33.33%
        assert res.stickiness_ratio == pytest.approx(33.33, abs=0.01)
        assert res.total_events == 5
        assert res.total_users == 3
        assert len(res.activity_trend) == 3


class TestActivationMetrics:
    def test_empty_events_returns_zero(self):
        res = compute_activation("prod-1", [])
        assert res.total_signups == 0
        assert res.activated_users == 0
        assert res.activation_rate_pct == 0.0
        assert res.median_time_to_activation_minutes is None

    def test_activation_calculation_and_median_time(self):
        events = [
            # u1: signs up at 09:00, activates at 09:10 (10 mins)
            _ev("u1", "signup_completed", "2026-10-01T09:00:00Z"),
            _ev("u1", "project_created", "2026-10-01T09:10:00Z"),
            # u2: signs up at 10:00, activates at 10:30 (30 mins)
            _ev("u2", "signup_completed", "2026-10-01T10:00:00Z"),
            _ev("u2", "project_created", "2026-10-01T10:30:00Z"),
            # u3: signs up at 11:00, never activates
            _ev("u3", "signup_completed", "2026-10-01T11:00:00Z"),
            # u4: signs up at 12:00, activates 10 days later (outside 7d window)
            _ev("u4", "signup_completed", "2026-10-01T12:00:00Z"),
            _ev("u4", "project_created", "2026-10-11T12:00:00Z"),
        ]
        res = compute_activation(
            "prod-1",
            events,
            signup_event="signup_completed",
            activation_event="project_created",
            attribution_window_days=7,
        )
        assert res.total_signups == 4
        assert res.activated_users == 2  # u1 and u2
        assert res.activation_rate_pct == 50.0  # 2/4 = 50%
        # Delays: 10 mins and 30 mins -> median = 20.0 mins
        assert res.median_time_to_activation_minutes == 20.0
        assert len(res.milestones) == 2
        assert res.milestones[0].users_completed == 4
        assert res.milestones[1].users_completed == 2


class TestFeatureAdoption:
    def test_empty_events(self):
        res = compute_feature_adoption("prod-1", [])
        assert res.total_active_users == 0
        assert res.features == []

    def test_feature_adoption_denominators_and_rates(self):
        events = [
            _ev("u1", "search", "2026-10-01T10:00:00Z", feature="search"),
            _ev("u1", "search", "2026-10-01T10:05:00Z", feature="search"),
            _ev("u2", "search", "2026-10-01T10:10:00Z", feature="search"),
            _ev("u2", "export", "2026-10-01T10:15:00Z", feature="export"),
            _ev("u3", "export", "2026-10-01T10:20:00Z", feature="export"),
            _ev("u4", "profile", "2026-10-01T10:25:00Z", feature="settings"),
        ]
        res = compute_feature_adoption("prod-1", events)
        assert res.total_active_users == 4
        feat_map = {f.feature_name: f for f in res.features}
        # search: used by u1, u2 -> 2 users (50%), 3 events
        assert feat_map["search"].unique_users == 2
        assert feat_map["search"].total_events == 3
        assert feat_map["search"].adoption_rate_pct == 50.0

        # export: used by u2, u3 -> 2 users (50%), 2 events
        assert feat_map["export"].unique_users == 2
        assert feat_map["export"].total_events == 2
        assert feat_map["export"].adoption_rate_pct == 50.0

        # settings: used by u4 -> 1 user (25%), 1 event
        assert feat_map["settings"].unique_users == 1
        assert feat_map["settings"].adoption_rate_pct == 25.0


class TestFunnelConversion:
    def test_empty_events(self):
        res = compute_funnel("prod-1", [], steps=["step1", "step2"])
        assert res.total_entered == 0
        assert res.total_completed == 0
        assert res.overall_conversion_pct == 0.0

    def test_chronological_ordering_enforced(self):
        # Steps: step1 -> step2 -> step3
        events = [
            # u1: step1 at 10:00 -> step2 at 10:05 -> step3 at 10:10 (all 3 completed)
            _ev("u1", "step1", "2026-10-01T10:00:00Z"),
            _ev("u1", "step2", "2026-10-01T10:05:00Z"),
            _ev("u1", "step3", "2026-10-01T10:10:00Z"),
            # u2: step1 at 11:00 -> step2 at 11:05 (drops off before step3)
            _ev("u2", "step1", "2026-10-01T11:00:00Z"),
            _ev("u2", "step2", "2026-10-01T11:05:00Z"),
            # u3: performs step2 at 09:00 BEFORE step1 at 12:00 -> should NOT qualify for step2
            _ev("u3", "step2", "2026-10-01T09:00:00Z"),
            _ev("u3", "step1", "2026-10-01T12:00:00Z"),
            # u4: step1 only
            _ev("u4", "step1", "2026-10-01T13:00:00Z"),
        ]
        res = compute_funnel("prod-1", events, steps=["step1", "step2", "step3"])
        assert res.total_entered == 4
        assert res.total_completed == 1
        assert res.overall_conversion_pct == 25.0  # 1/4

        steps = res.steps
        # step 1: 4 users, 100%
        assert steps[0].step_name == "step1"
        assert steps[0].user_count == 4
        assert steps[0].conversion_from_prev_pct == 100.0

        # step 2: 2 users (u1, u2), 2/4 = 50%
        assert steps[1].step_name == "step2"
        assert steps[1].user_count == 2
        assert steps[1].conversion_from_prev_pct == 50.0
        assert steps[1].drop_off_pct == 50.0

        # step 3: 1 user (u1), 1/2 = 50% from step 2
        assert steps[2].step_name == "step3"
        assert steps[2].user_count == 1
        assert steps[2].conversion_from_prev_pct == 50.0
        assert steps[2].drop_off_pct == 50.0


class TestCohortRetention:
    def test_empty_events(self):
        res = compute_retention("prod-1", [])
        assert res.cohorts == []

    def test_retention_and_immature_cohorts(self):
        events = [
            # Cohort 2026-10-01: u1, u2
            _ev("u1", "visit", "2026-10-01T10:00:00Z"),
            _ev("u2", "visit", "2026-10-01T10:00:00Z"),
            # u1 returns on Day 1 (2026-10-02) and Day 3 (2026-10-04)
            _ev("u1", "visit", "2026-10-02T10:00:00Z"),
            _ev("u1", "visit", "2026-10-04T10:00:00Z"),
            # Cohort 2026-10-04: u3 joins on 2026-10-04 (max date in dataset)
            _ev("u3", "visit", "2026-10-04T12:00:00Z"),
        ]
        res = compute_retention("prod-1", events, retention_days=[1, 3, 7])
        assert len(res.cohorts) == 2

        cohort_oct1 = res.cohorts[0]
        assert cohort_oct1.cohort_date == "2026-10-01"
        assert cohort_oct1.cohort_size == 2
        # Day 1: u1 returned (1/2 = 50.0%)
        assert cohort_oct1.retention_by_day["day_1"] == 50.0
        # Day 3: u1 returned (1/2 = 50.0%)
        assert cohort_oct1.retention_by_day["day_3"] == 50.0
        # Day 7: 2026-10-08 is beyond max date (2026-10-04), so it is immature -> None
        assert cohort_oct1.retention_by_day["day_7"] is None

        cohort_oct4 = res.cohorts[1]
        assert cohort_oct4.cohort_date == "2026-10-04"
        assert cohort_oct4.cohort_size == 1
        # For Oct 4 cohort, Day 1 is Oct 5 which is in the future -> None
        assert cohort_oct4.retention_by_day["day_1"] is None
        assert cohort_oct4.retention_by_day["day_3"] is None
        assert cohort_oct4.retention_by_day["day_7"] is None


class TestDateRange:
    EVENTS = [
        # u1 signs up before the range, u2 inside it, u3 after it.
        _ev("u1", "signup_completed", "2026-10-01T10:00:00Z"),
        _ev("u1", "project_created", "2026-10-10T10:00:00Z"),
        _ev("u2", "signup_completed", "2026-10-10T10:00:00Z"),
        _ev("u2", "project_created", "2026-10-12T10:00:00Z"),
        _ev("u3", "signup_completed", "2026-10-13T10:00:00Z"),
    ]
    RANGE = {"start_date": date(2026, 10, 9), "end_date": date(2026, 10, 11)}

    def test_overview_rolling_windows_look_back_before_start(self):
        res = compute_overview("prod-1", self.EVENTS, **self.RANGE)
        assert res.total_events == 2
        assert res.dau == 2
        only_u1_before = self.EVENTS[:1] + self.EVENTS[2:3]
        res = compute_overview("prod-1", only_u1_before, **self.RANGE)
        assert res.total_users == 1
        assert res.mau == 2  # u1 was active 9 days earlier

    def test_activation_selects_by_signup_date(self):
        res = compute_activation("prod-1", self.EVENTS, **self.RANGE)
        assert res.total_signups == 1
        assert res.activated_users == 1  # activation after end_date still counts

    def test_funnel_selects_by_entry_date(self):
        res = compute_funnel(
            "prod-1",
            self.EVENTS,
            steps=["signup_completed", "project_created"],
            **self.RANGE,
        )
        assert [s.user_count for s in res.steps] == [1, 1]

    def test_retention_selects_by_first_seen_date(self):
        res = compute_retention(
            "prod-1", self.EVENTS, retention_days=[2], **self.RANGE
        )
        assert [c.cohort_date for c in res.cohorts] == ["2026-10-10"]
        assert res.cohorts[0].retention_by_day["day_2"] == 100.0
