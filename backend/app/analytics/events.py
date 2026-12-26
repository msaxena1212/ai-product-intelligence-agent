from typing import NamedTuple


class EventNames(NamedTuple):
    """Which of a product's events mark each step of the funnel, in order."""

    signup: str
    activation: str
    usage: str


DEFAULT_EVENTS = EventNames("signup_completed", "project_created", "feature_used")


def event_label(name: str) -> str:
    """"signup_completed" becomes "Signup completed"."""
    text = name.replace("_", " ").replace("-", " ").strip()
    return text[:1].upper() + text[1:]
