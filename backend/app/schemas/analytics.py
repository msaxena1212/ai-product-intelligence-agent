from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class DailyActivityItem(BaseModel):
    date: str
    active_users: int
    total_events: int


class OverviewResponse(BaseModel):
    product_id: str
    dau: int = Field(description="Latest day's active users")
    wau: int = Field(description="Rolling 7-day distinct active users")
    mau: int = Field(description="Rolling 30-day distinct active users")
    stickiness_ratio: float = Field(description="DAU / MAU ratio percentage")
    total_events: int
    total_users: int
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    activity_trend: list[DailyActivityItem] = []


class ActivationMilestone(BaseModel):
    step_name: str
    users_completed: int
    conversion_pct: float


class ActivationResponse(BaseModel):
    product_id: str
    total_signups: int
    activated_users: int
    activation_rate_pct: float
    median_time_to_activation_minutes: Optional[float] = None
    activation_event: str
    attribution_window_days: int
    milestones: list[ActivationMilestone] = []


class FeatureAdoptionItem(BaseModel):
    feature_name: str
    unique_users: int
    total_events: int
    adoption_rate_pct: float


class FeatureAdoptionResponse(BaseModel):
    product_id: str
    total_active_users: int
    features: list[FeatureAdoptionItem] = []


class FunnelStepItem(BaseModel):
    step_order: int
    step_name: str
    user_count: int
    conversion_from_prev_pct: float
    overall_conversion_pct: float
    drop_off_pct: float


class FunnelResponse(BaseModel):
    product_id: str
    total_entered: int
    total_completed: int
    overall_conversion_pct: float
    steps: list[FunnelStepItem] = []


class RetentionCohortItem(BaseModel):
    cohort_date: str
    cohort_size: int
    retention_by_day: dict[str, Optional[float]] = {}


class RetentionResponse(BaseModel):
    product_id: str
    cohort_period: str = "day"
    average_retention: dict[str, Optional[float]] = {}
    cohorts: list[RetentionCohortItem] = []


class InsightGroup(BaseModel):
    label: str
    count: int
    total: Optional[int] = Field(None, description="Empty when the count stands alone")
    pct: Optional[float] = None


class InsightEvidence(BaseModel):
    measure: str = Field(description="What the group counts mean")
    start_date: str
    end_date: str
    groups: list[InsightGroup]
    p_value: Optional[float] = Field(
        None, description="Chance of a difference this large if nothing was going on"
    )


class InsightRecommendation(BaseModel):
    title: str
    description: str
    success_metric: str


class InsightItem(BaseModel):
    insight_type: str
    severity: Literal["high", "medium"]
    title: str
    description: str
    evidence: InsightEvidence
    recommendation: InsightRecommendation


class SkippedCheck(BaseModel):
    check: str
    reason: str


class InsightsResponse(BaseModel):
    product_id: str
    checks_run: int
    skipped: list[SkippedCheck] = []
    insights: list[InsightItem] = []


class AssistantStatus(BaseModel):
    ready: bool
    model: str
    reason: Optional[str] = None


class QuestionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=300)


class Fact(BaseModel):
    label: str
    value: str


class AnswerResponse(BaseModel):
    answer: str = Field(description="Worked out by code, not by the model")
    comment: Optional[str] = Field(None, description="The model's own wording")
    topic: Optional[str] = None
    period: Optional[str] = None
    facts: list[Fact] = Field([], description="The figures the answer is based on")
    withheld: bool = Field(
        False, description="The comment had a number that isn't in the facts"
    )


class EventCount(BaseModel):
    event_name: str
    users: int = Field(description="People with at least one of these events")


class IngestionJobSummary(BaseModel):
    id: str
    product_id: str
    filename: str
    status: str
    total_rows: int
    accepted_rows: int
    rejected_rows: int
    created_at: datetime
    completed_at: Optional[datetime] = None
    error_summary: Optional[dict[str, Any]] = None
