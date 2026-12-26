"""Tests for the AI question box, with a stand-in for the model."""

import json
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from app.llm import ollama
from app.schemas.analytics import Fact
from app.services import assistant

FACTS = [Fact(label="Activated", value="1,212 people, which is 53%")]


@pytest.fixture
def model(monkeypatch):
    """Replies in order; records what the model was sent."""

    class Model:
        replies: list = []
        prompts: list[str] = []

    fake = Model()
    fake.replies, fake.prompts = [], []

    def chat(system, user, *, max_tokens, schema=None):
        fake.prompts.append(user)
        reply = fake.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(ollama, "check_ready", lambda: None)
    monkeypatch.setattr(ollama, "chat", chat)
    return fake


def _choice(topic):
    return json.dumps({"topic": topic})


def _ask(client, product_id, question="How are we doing?"):
    return client.post(f"/api/v1/products/{product_id}/ask", json={"question": question})


@pytest.mark.parametrize(
    "answer, supported",
    [
        ("53% activated.", True),
        ("1212 people activated.", True),
        ("Just over half activated.", True),
        ("1. Web: 53%\n2. Android: 53%", True),  # list numbering
        ("54% activated.", False),
        ("53 people activated.", False),  # 53 is a percentage in the facts
        ("That's 1,212 of 2,287 people.", False),
        ("Between Oct 1 and Oct 10, 53 percent activated.", True),
    ],
)
def test_numbers_must_come_from_the_facts(answer, supported):
    period = "Oct 1 – Oct 10, 2026"
    assert assistant.numbers_are_supported(answer, FACTS, period) is supported


@pytest.mark.parametrize(
    "question, days",
    [
        ("Did usage grow this week?", 7),
        ("What happened in the last 30 days?", 30),
        ("How many monthly users are there?", 30),
        ("Which features are used most?", None),
    ],
)
def test_period_comes_from_the_question(question, days):
    assert assistant._days(question) == days


def _event(user, name, day, platform="web", feature=None):
    return SimpleNamespace(
        user_id=user,
        event_name=name,
        event_timestamp=datetime(2026, 10, day, 9, tzinfo=timezone.utc),
        platform=platform,
        feature=feature,
    )


def test_summaries_state_the_right_conclusion():
    events = []
    for n in range(10):
        platform = "web" if n < 5 else "android"
        events.append(_event(f"u{n}", "signup_completed", 1, platform, "onboarding"))
        if n < 4 or n == 9:  # 4 of 5 on web, 1 of 5 on Android
            events.append(_event(f"u{n}", "project_created", 2, platform, "projects"))
        if n < 4:
            events.append(_event(f"u{n}", "feature_used", 14, platform, "tasks"))
    first, last = date(2026, 10, 1), date(2026, 10, 14)

    def summary(topic):
        fact = assistant.FACTS[topic](events, first, last)[0]
        assert fact.label == "Summary"
        return fact.value

    assert summary("usage").startswith("Usage fell: 4 people")
    assert "Highest to lowest: Web 80%, Android 20%" in summary("activation")
    assert "Onboarding (100%), Projects (50%), Tasks (40%)" in summary("features")
    assert "between Signup completed and Project created: 5 of 10 people (50%)" in summary(
        "funnel"
    )
    assert summary("retention") == "50% of new users are active again the next day, and 0% on day 7"


@pytest.mark.parametrize("topic", list(assistant.FACTS))
def test_every_topic_answers_from_computed_facts(client, product_id, model, topic):
    model.replies = [_choice(topic), "Here is a summary."]
    response = _ask(client, product_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["topic"] == topic
    if body["comment"]:  # None when the sample data has nothing to report
        assert body["comment"] == "Here is a summary."
        assert body["answer"].rstrip(".") in model.prompts[1]


def test_comment_with_an_invented_number_is_withheld(client, product_id, model):
    model.replies = [_choice("usage"), "You have 987654 active users."]
    body = _ask(client, product_id).json()
    assert body["withheld"] is True
    assert body["comment"] is None
    assert "987654" not in body["answer"]
    assert body["facts"]


def test_unrelated_question_is_declined_without_a_second_call(client, product_id, model):
    model.replies = [_choice("other")]
    body = _ask(client, product_id, "What is the capital of France?").json()
    assert body["answer"] == assistant.OTHER_ANSWER
    assert body["facts"] == []


def test_platform_question_is_not_declined(client, product_id, model):
    model.replies = [_choice("other"), "Here is a summary."]
    body = _ask(client, product_id, "Is Android worse than iPhone?").json()
    assert body["topic"] == "activation"


def test_model_is_not_asked_for_a_verdict(client, product_id, model):
    model.replies = [_choice("usage")]
    body = _ask(client, product_id, "Is our usage good?").json()
    assert body["answer"].endswith(assistant.NO_BENCHMARK)
    assert body["comment"] is None


def test_model_failure_returns_503_and_frees_the_lock(client, product_id, model):
    model.replies = [ollama.LLMError("Can't reach Ollama."), _choice("other")]
    response = _ask(client, product_id)
    assert response.status_code == 503
    assert response.json()["detail"] == "Can't reach Ollama."
    assert _ask(client, product_id).status_code == 200


def test_unreadable_choice_returns_503(client, product_id, model):
    model.replies = ["not json"]
    assert _ask(client, product_id).status_code == 503


def test_turned_off_is_reported(client, product_id, monkeypatch):
    settings = ollama.get_settings().model_copy(update={"llm_enabled": False})
    monkeypatch.setattr(ollama, "get_settings", lambda: settings)
    status = client.get("/api/v1/assistant/status").json()
    assert status["ready"] is False
    assert "turned off" in status["reason"]
    assert _ask(client, product_id).status_code == 503


def test_bad_questions_and_products_are_rejected(client, product_id):
    assert _ask(client, product_id, "  ").status_code == 422
    assert _ask(client, product_id, "x" * 301).status_code == 422
    assert _ask(client, "00000000-0000-0000-0000-000000000000").status_code == 404
