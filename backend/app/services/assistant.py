"""Answers questions about a product's data with a small language model.

The model never sees raw events and never calculates:
1. It picks which topic the question is about, from a fixed list.
2. The analytics functions compute the figures. Each topic starts with a summary
   written by code, because small models rank and compare numbers badly.
3. The summary is the answer. The model adds a comment that fits the question,
   using those figures only.
4. A comment with a number that isn't in the figures is withheld.
"""

import json
import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Sequence

from app.analytics import metrics
from app.analytics.events import DEFAULT_EVENTS, EventNames, event_label
from app.analytics.insights import PLATFORM_LABEL, compute_insights
from app.llm import ollama
from app.schemas.analytics import AnswerResponse, Fact

TOPICS = {
    "usage": "active users, growth, stickiness, how busy the product is",
    "activation": "new users, signups, activation rate, comparing Android, iPhone and web",
    "features": "which features are used most or least",
    "funnel": "steps after signup and where people drop off",
    "retention": "whether new users come back later",
    "problems": "what is wrong with the product, what to fix or improve first",
    "other": "money, revenue, prices, customers' opinions, competitors, or anything not listed above",
}
MAX_FEATURES = 10

CHOOSE_PROMPT = (
    "Pick the topic of a question about a software product's usage.\n"
    + "\n".join(f"- {name}: {text}" for name, text in TOPICS.items())
)
CHOOSE_SCHEMA = {
    "type": "object",
    "properties": {"topic": {"type": "string", "enum": list(TOPICS)}},
    "required": ["topic"],
}
ANSWER_PROMPT = (
    "Answer the question in one or two short, plain sentences, using only the "
    "facts given. The Summary is the main point, so base the answer on it and "
    "include the numbers that support it. Don't write lists. Copy numbers exactly "
    "as written. Never calculate or estimate new numbers. If the facts don't "
    "answer the question, say so."
)
NO_BENCHMARK = (
    "There is nothing here to compare that with, so I can't say whether it is good or bad."
)
OTHER_ANSWER = (
    "I can only answer questions about this product's usage, activation, features, "
    "funnel, retention and problems."
)


def _days(question: str) -> int | None:
    """The period the question asks about, or None for all the data."""
    if re.search(r"\b(week|weekly|(7|seven) days)\b", question, re.IGNORECASE):
        return 7
    if re.search(r"\b(month|monthly|(30|thirty) days)\b", question, re.IGNORECASE):
        return 30
    return None


def _choose_topic(question: str) -> str:
    reply = ollama.chat(CHOOSE_PROMPT, question, max_tokens=20, schema=CHOOSE_SCHEMA)
    try:
        topic = json.loads(reply)["topic"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ollama.LLMError("The model didn't understand the question.") from exc
    # The model often misses that these are about comparing platforms.
    if topic == "other" and re.search(
        r"\b(android|iphone|ios|platforms?)\b", question, re.IGNORECASE
    ):
        return "activation"
    return topic


def _percent(value: float) -> str:
    return f"{value:.0f}%" if value >= 10 or value == 0 else f"{value:.1f}%"


def _summary(text: str) -> Fact:
    return Fact(label="Summary", value=text)


def _usage(events, start, end, names=DEFAULT_EVENTS) -> list[Fact]:
    now = metrics.compute_overview("", events, start, end)

    def active(first: date, last: date) -> int:
        return len(
            {
                str(e.user_id)
                for e in events
                if first <= metrics._to_utc_date(e.event_timestamp) <= last
            }
        )

    previous_start = end - timedelta(days=13)
    first_event = metrics._to_utc_date(min(e.event_timestamp for e in events))
    facts = [
        Fact(label=f"People active on {end:%b} {end.day}", value=f"{now.dau:,}"),
        Fact(label="People active in the latest 7 days", value=f"{now.wau:,}"),
        Fact(label="People active in the latest 30 days", value=f"{now.mau:,}"),
        Fact(label="Stickiness (daily ÷ monthly users)", value=_percent(now.stickiness_ratio)),
        Fact(label="People active in this period", value=f"{now.total_users:,}"),
        Fact(label="Events in this period", value=f"{now.total_events:,}"),
    ]
    if first_event <= previous_start:  # the week before is fully covered
        before = active(previous_start, end - timedelta(days=7))
        facts.insert(
            2, Fact(label="People active in the 7 days before that", value=f"{before:,}")
        )
        change = now.wau - before
        if change:
            summary = (
                f"Usage {'grew' if change > 0 else 'fell'}: {now.wau:,} people were active "
                f"in the latest 7 days, {'up' if change > 0 else 'down'} from "
                f"{before:,} in the 7 days before"
            )
        else:
            summary = f"Usage was flat: {now.wau:,} people were active in each of the last two weeks"
    else:
        summary = f"{now.wau:,} people were active in the latest 7 days"
    summary += f". {now.mau:,} people were active in the latest 30 days"
    return [_summary(summary), *facts]


def _activation(events, start, end, names=DEFAULT_EVENTS) -> list[Fact]:
    result = metrics.compute_activation(
        "", events, names.signup, names.activation, start_date=start, end_date=end
    )
    if not result.total_signups:
        return []
    summary = f"{_percent(result.activation_rate_pct)} of new users activated"
    facts = [
        Fact(label="New users", value=f"{result.total_signups:,}"),
        Fact(
            label=f"Activated ({event_label(names.activation)} within 7 days)",
            value=f"{result.activated_users:,}, which is {_percent(result.activation_rate_pct)}",
        ),
    ]
    minutes = result.median_time_to_activation_minutes
    if minutes is not None:
        facts.append(Fact(label="Median time to activate", value=f"{minutes:.0f} minutes"))

    by_platform = defaultdict(list)
    for event in events:
        if event.platform:
            by_platform[event.platform.strip().lower()].append(event)
    rates = []
    if len(by_platform) > 1:
        for name, platform_events in sorted(by_platform.items()):
            part = metrics.compute_activation(
                "",
                platform_events,
                names.signup,
                names.activation,
                start_date=start,
                end_date=end,
            )
            if part.total_signups:
                rates.append((part.activation_rate_pct, PLATFORM_LABEL.get(name, name)))
                facts.append(
                    Fact(
                        label=f"Activation rate on {PLATFORM_LABEL.get(name, name)}",
                        value=f"{_percent(part.activation_rate_pct)} "
                        f"of {part.total_signups:,} new users",
                    )
                )
    if len(rates) > 1 and min(rates)[0] < max(rates)[0]:
        summary += ". Highest to lowest: " + ", ".join(
            f"{name} {_percent(rate)}" for rate, name in sorted(rates, reverse=True)
        )
    return [_summary(summary), *facts]


def _features(events, start, end, names=DEFAULT_EVENTS) -> list[Fact]:
    result = metrics.compute_feature_adoption("", events, start, end)
    if not result.features:
        return []
    most, least = result.features[:3], result.features[-1]
    summary = "Most used, in order: " + ", ".join(
        f"{event_label(item.feature_name)} ({_percent(item.adoption_rate_pct)})" for item in most
    )
    if len(result.features) > 3:
        summary += (
            f". Least used: {event_label(least.feature_name)} "
            f"({_percent(least.adoption_rate_pct)})"
        )
    facts = [
        Fact(
            label=event_label(item.feature_name),
            value=f"used by {_percent(item.adoption_rate_pct)} of active users "
            f"({item.unique_users:,} people)",
        )
        for item in result.features[:MAX_FEATURES]
    ]
    return [_summary(summary), *facts]


def _funnel(events, start, end, names=DEFAULT_EVENTS) -> list[Fact]:
    result = metrics.compute_funnel("", events, list(names), start_date=start, end_date=end)
    if not result.total_entered:
        return []
    worst = max(
        range(1, len(result.steps)),
        key=lambda i: result.steps[i - 1].user_count - result.steps[i].user_count,
    )
    before, after = result.steps[worst - 1], result.steps[worst]
    facts = [
        _summary(
            f"The biggest loss is between {event_label(before.step_name)} and "
            f"{event_label(after.step_name)}: {before.user_count - after.user_count:,} of "
            f"{before.user_count:,} people ({_percent(after.drop_off_pct)}) stop there"
        )
    ]
    for step in result.steps:
        value = f"{step.user_count:,} people"
        if step.step_order > 1:
            value += (
                f", {_percent(step.conversion_from_prev_pct)} of the previous step "
                f"({_percent(step.drop_off_pct)} lost)"
            )
        facts.append(Fact(label=f"Step {step.step_order}, {event_label(step.step_name)}", value=value))
    return facts


def _retention(events, start, end, names=DEFAULT_EVENTS) -> list[Fact]:
    result = metrics.compute_retention("", events, start_date=start, end_date=end)
    facts, rates = [], []
    for day in (1, 3, 7, 14, 30):
        # Weighted by cohort size, like the dashboard's "All users" row.
        cohorts = [
            (c.cohort_size, c.retention_by_day[f"day_{day}"])
            for c in result.cohorts
            if c.retention_by_day[f"day_{day}"] is not None
        ]
        size = sum(n for n, _ in cohorts)
        if size:
            rate = sum(n * pct for n, pct in cohorts) / size
            rates.append((day, _percent(rate)))
            facts.append(
                Fact(
                    label=f"Active again exactly {day} day{'s' if day > 1 else ''} after first use",
                    value=_percent(rate),
                )
            )
    if not rates:
        return []
    summary = f"{rates[0][1]} of new users are active again the next day"
    if len(rates) > 1:
        summary += f", and {rates[-1][1]} on day {rates[-1][0]}"
    return [_summary(summary), *facts]


def _problems(events, start, end, names=DEFAULT_EVENTS) -> list[Fact]:
    result = compute_insights("", events, names)
    if not result.insights:
        return [_summary(f"No problems found by the {result.checks_run} checks that ran")]
    first = result.insights[0]
    summary = (
        f"Fix this first: {first.title}. {first.description} "
        f"Suggestion: {first.recommendation.title}"
    )
    facts = [
        Fact(
            label=f"{item.severity.capitalize()} priority: {item.title}",
            value=f"{item.description} Suggestion: {item.recommendation.title}.",
        )
        for item in result.insights
    ]
    return [_summary(summary), *facts]


FACTS = {
    "usage": _usage,
    "activation": _activation,
    "features": _features,
    "funnel": _funnel,
    "retention": _retention,
    "problems": _problems,
}


def _numbers(text: str) -> set[tuple[str, bool]]:
    """Every number in the text, and whether it is a percentage."""
    text = re.sub(r"^\s*\d+[.)]\s+", "", text, flags=re.MULTILINE)  # list numbering
    found = re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(%|percent)?", text)
    return {(number.replace(",", "").rstrip("."), bool(sign)) for number, sign in found}


def numbers_are_supported(text: str, facts: list[Fact], period: str) -> bool:
    known = _numbers(period + "\n" + "\n".join(f"{f.label}: {f.value}" for f in facts))
    return _numbers(text) <= known


def answer_question(
    question: str, events: Sequence[Any], names: EventNames = DEFAULT_EVENTS
) -> AnswerResponse:
    """Raises LLMError when the model can't be used."""
    if not events:
        return AnswerResponse(answer="This product has no events yet. Import a CSV first.")

    topic = _choose_topic(question)
    if topic not in FACTS:
        return AnswerResponse(answer=OTHER_ANSWER)

    first = metrics._to_utc_date(min(e.event_timestamp for e in events))
    end = metrics._to_utc_date(max(e.event_timestamp for e in events))
    # Insights always use all the data.
    days = None if topic == "problems" else _days(question)
    start: date = max(first, end - timedelta(days=days - 1)) if days else first
    period = f"{start:%b} {start.day} – {end:%b} {end.day}, {end.year}"

    facts = FACTS[topic](events, start, end, names)
    if not facts:
        return AnswerResponse(
            answer="There isn't enough data in this period to answer that.",
            topic=topic,
            period=period,
        )

    # The model makes up a verdict when asked for one, whatever the prompt says.
    if re.search(r"\b(good|bad|healthy|normal|poor|great)\b", question, re.IGNORECASE):
        return AnswerResponse(
            answer=f"{facts[0].value}. {NO_BENCHMARK}",
            topic=topic,
            period=period,
            facts=facts[1:],
        )

    lines = "\n".join(f"- {fact.label}: {fact.value}" for fact in facts)
    comment = ollama.chat(
        ANSWER_PROMPT,
        f"Facts for {period}:\n{lines}\n\nQuestion: {question}",
        max_tokens=160,
    )
    supported = numbers_are_supported(comment, facts, period)
    return AnswerResponse(
        answer=f"{facts[0].value}.",
        comment=comment if supported else None,
        topic=topic,
        period=period,
        facts=facts[1:],
        withheld=not supported,
    )
