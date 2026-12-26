"""Tests for the insight rules, using small datasets built by hand."""

import csv
import io
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import select

from app.analytics.insights import compute_insights
from app.database.session import get_db
from app.main import app
from app.models import Insight, Recommendation

START = datetime(2026, 10, 1, 9, tzinfo=timezone.utc)


def _ev(user, name, day, minutes=0, platform="web"):
    return SimpleNamespace(
        user_id=user,
        event_name=name,
        event_timestamp=START + timedelta(days=day, minutes=minutes),
        feature=None,
        platform=platform,
    )


def _signups(prefix, day, total, activated, platform="web", returned=0):
    """`total` signups on one day; the first `activated` do the whole funnel."""
    events = []
    for n in range(total):
        user = f"{prefix}{n}"
        events.append(_ev(user, "signup_completed", day, 0, platform))
        if n < activated:
            events.append(_ev(user, "project_created", day, 5, platform))
            events.append(_ev(user, "feature_used", day, 10, platform))
        if n < returned:
            events.append(_ev(user, "feature_used", day + 2, 0, platform))
    return events


def _end(day):
    """One old user's event, which sets where the data ends."""
    return [_ev("someone-old", "page_viewed", day)]


def _find(events, insight_type):
    result = compute_insights("p", events)
    return [i for i in result.insights if i.insight_type == insight_type]


def test_no_events_skips_every_check():
    result = compute_insights("p", [])
    assert result.insights == []
    assert result.checks_run == 0
    assert len(result.skipped) == 5


class TestPlatformGap:
    def test_reports_the_weaker_platform_with_its_numbers(self):
        events = (
            _signups("w", 0, 100, 60)
            + _signups("a", 0, 50, 10, "android")
            + _end(20)
        )
        [insight] = _find(events, "platform_activation_gap")
        assert "Android" in insight.title
        assert insight.severity == "high"
        # 60% of 50 is 30, and 10 activated.
        assert "about 20 more" in insight.description
        assert [(g.label, g.count, g.total, g.pct) for g in insight.evidence.groups] == [
            ("Web", 60, 100, 60.0),
            ("Android", 10, 50, 20.0),
        ]

    def test_ignores_equal_platforms(self):
        events = _signups("w", 0, 100, 60) + _signups("a", 0, 50, 29, "android") + _end(20)
        assert _find(events, "platform_activation_gap") == []

    def test_ignores_a_gap_that_could_be_chance(self):
        events = _signups("w", 0, 40, 24) + _signups("a", 0, 30, 13, "android") + _end(20)
        assert _find(events, "platform_activation_gap") == []

    def test_ignores_platforms_with_few_users(self):
        events = _signups("w", 0, 100, 60) + _signups("a", 0, 29, 0, "android") + _end(20)
        assert _find(events, "platform_activation_gap") == []

    def test_ignores_users_without_a_complete_first_week(self):
        # The Android users signed up 7 days before the data ends.
        events = _signups("w", 0, 100, 60) + _signups("a", 13, 50, 0, "android") + _end(20)
        assert _find(events, "platform_activation_gap") == []
        events = _signups("w", 0, 100, 60) + _signups("a", 12, 50, 0, "android") + _end(20)
        assert len(_find(events, "platform_activation_gap")) == 1


class TestFunnelDrop:
    def test_reports_the_biggest_loss(self):
        [insight] = _find(_signups("w", 0, 100, 35) + _end(20), "funnel_drop_off")
        assert insight.title == "65% of new users stop after “Signup completed”"
        assert insight.severity == "high"
        assert [g.count for g in insight.evidence.groups] == [100, 35, 35]

    def test_ignores_a_healthy_funnel(self):
        assert _find(_signups("w", 0, 100, 61) + _end(20), "funnel_drop_off") == []

    def test_is_skipped_when_events_have_other_names(self):
        events = [_ev(f"u{n}", "signup_completed", 0) for n in range(50)] + _end(20)
        result = compute_insights("p", events)
        assert result.insights == []
        reasons = {s.check: s.reason for s in result.skipped}
        assert "project_created" in reasons["Funnel drop-off"]


class TestTrends:
    # Data ends on day 40, so the periods are signups on days 5-18 and 19-32.
    def _two_periods(self, before, after, **kwargs):
        return (
            _end(0)
            + _signups("b", 10, 60, before, returned=kwargs.get("returned_before", 0))
            + _signups("n", 25, 60, after, returned=kwargs.get("returned_after", 0))
            + _end(40)
        )

    def test_reports_falling_activation(self):
        [insight] = _find(self._two_periods(48, 24), "activation_drop")
        assert [g.pct for g in insight.evidence.groups] == [80.0, 40.0]
        assert insight.evidence.groups[1].label == "Signed up Oct 20 – Nov 2"

    def test_ignores_rising_activation(self):
        assert _find(self._two_periods(24, 48), "activation_drop") == []

    def test_reports_falling_retention(self):
        events = self._two_periods(48, 48, returned_before=40, returned_after=15)
        [insight] = _find(events, "retention_drop")
        assert [g.count for g in insight.evidence.groups] == [40, 15]
        assert _find(events, "activation_drop") == []

    def test_is_skipped_without_enough_history(self):
        result = compute_insights("p", _signups("b", 0, 60, 40) + _end(20))
        assert "Activation over time" in {s.check for s in result.skipped}


class TestWeeklyUsers:
    def _weeks(self, before, after):
        return (
            [_ev(f"u{n}", "page_viewed", n % 7) for n in range(before)]
            + [_ev(f"u{n}", "page_viewed", 7 + n % 7) for n in range(after)]
        )

    def test_reports_a_fall(self):
        [insight] = _find(self._weeks(200, 100), "weekly_users_drop")
        assert insight.severity == "high"
        assert [g.count for g in insight.evidence.groups] == [200, 100]

    def test_ignores_a_small_fall(self):
        assert _find(self._weeks(200, 170), "weekly_users_drop") == []


class TestInsightsAPI:
    def _saved(self, model, product_id):
        # The fixture's session, so this sees the uncommitted test data.
        sessions = app.dependency_overrides[get_db]()
        try:
            return [
                row.title
                for row in next(sessions).scalars(
                    select(model).where(model.product_id == product_id)
                )
            ]
        finally:
            sessions.close()

    def _import(self, client, product_id, events):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["user_id", "event_name", "event_timestamp", "platform"])
        for e in events:
            writer.writerow(
                [e.user_id, e.event_name, e.event_timestamp.isoformat(), e.platform]
            )
        response = client.post(
            f"/api/v1/products/{product_id}/ingestion/csv",
            files={"file": ("events.csv", buffer.getvalue().encode(), "text/csv")},
        )
        assert response.status_code == 201, response.text

    def _new_product(self, client):
        response = client.post(
            "/api/v1/products", json={"name": "Insights", "slug": "pytest-insights"}
        )
        return response.json()["id"]

    def test_saves_once_and_replaces_after_an_import(self, client):
        pid = self._new_product(client)
        url = f"/api/v1/products/{pid}/analytics/insights"
        self._import(client, pid, _signups("w", 0, 100, 35) + _end(20))

        for _ in range(2):
            response = client.get(url)
            assert response.status_code == 200, response.text
            [insight] = response.json()["insights"]
            assert self._saved(Insight, uuid.UUID(pid)) == [insight["title"]]
            assert self._saved(Recommendation, uuid.UUID(pid)) == [
                insight["recommendation"]["title"]
            ]

        # More signups that all activate, so the problem goes away.
        self._import(client, pid, _signups("x", 1, 200, 200))
        assert client.get(url).json()["insights"] == []
        assert self._saved(Insight, uuid.UUID(pid)) == []
        assert self._saved(Recommendation, uuid.UUID(pid)) == []

    def test_custom_event_names_give_the_same_results(self, client):
        events = (
            _signups("w", 0, 100, 60) + _signups("a", 0, 50, 10, "android") + _end(20)
        )
        renamed = {
            "signup_completed": "Account opened",
            "project_created": "first-order",
            "feature_used": "browse",
        }
        for event in events:
            event.event_name = renamed.get(event.event_name, event.event_name)

        pid = self._new_product(client)
        url = f"/api/v1/products/{pid}"
        self._import(client, pid, events)
        before = client.get(f"{url}/analytics/insights").json()
        assert before["insights"] == []
        assert len(before["skipped"]) == 5

        response = client.put(
            f"{url}/event-names",
            json={
                "signup_event": " Account opened ",
                "activation_event": "first-order",
                "usage_event": "browse",
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["signup_event"] == "Account opened"

        # No new import: changing the names alone must refresh the results.
        insights = client.get(f"{url}/analytics/insights").json()["insights"]
        assert [i["insight_type"] for i in insights] == [
            "platform_activation_gap",
            "funnel_drop_off",
        ]
        assert "“First order”" in insights[1]["description"]
        assert len(self._saved(Insight, uuid.UUID(pid))) == 2

        activation = client.get(f"{url}/analytics/activation").json()
        assert (activation["total_signups"], activation["activated_users"]) == (150, 70)
        funnel = client.get(f"{url}/analytics/funnel").json()
        assert [step["user_count"] for step in funnel["steps"]] == [150, 70, 70]
        names = client.get(f"{url}/analytics/event-names").json()
        assert names[0] == {"event_name": "Account opened", "users": 150}

    def test_changed_names_replace_saved_insights(self, client):
        pid = self._new_product(client)
        url = f"/api/v1/products/{pid}"
        self._import(client, pid, _signups("w", 0, 100, 35) + _end(20))
        client.get(f"{url}/analytics/insights")
        assert len(self._saved(Insight, uuid.UUID(pid))) == 1
        client.put(
            f"{url}/event-names",
            json={"signup_event": "a", "activation_event": "b", "usage_event": "c"},
        )
        assert client.get(f"{url}/analytics/insights").json()["insights"] == []
        assert self._saved(Insight, uuid.UUID(pid)) == []

    def test_bad_event_names_are_rejected(self, client):
        url = f"/api/v1/products/{self._new_product(client)}/event-names"
        good = {"signup_event": "a", "activation_event": "b", "usage_event": "c"}
        for bad in ({"usage_event": "a "}, {"signup_event": " "}, {"signup_event": "x" * 256}):
            assert client.put(url, json=good | bad).status_code == 422
        unknown = "/api/v1/products/00000000-0000-0000-0000-000000000000/event-names"
        assert client.put(unknown, json=good).status_code == 404

    def test_unknown_product_returns_404(self, client):
        url = "/api/v1/products/00000000-0000-0000-0000-000000000000/analytics/insights"
        assert client.get(url).status_code == 404
