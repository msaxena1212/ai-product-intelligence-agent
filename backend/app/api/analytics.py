from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from app.analytics import metrics
from app.analytics.insights import compute_insights
from app.api.auth import require_account
from app.database.session import get_db
from app.models.ingestion import IngestionJob, ProductEvent
from app.models.product import Product
from app.schemas.analytics import (
    ActivationResponse,
    EventCount,
    FeatureAdoptionResponse,
    FunnelResponse,
    IngestionJobSummary,
    InsightsResponse,
    OverviewResponse,
    RetentionResponse,
)
from app.services.insights import insights_version, save_insights


router = APIRouter(
    prefix="/products/{product_id}/analytics",
    tags=["Product Analytics"],
)


def _get_product_or_404(product_id: UUID, db: Session) -> Product:
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )
    return product


def _utc_midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _get_product_events(
    product_id: UUID,
    db: Session,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> list[Row]:
    # Only the columns the metrics need: far faster than loading full objects.
    query = select(
        ProductEvent.user_id,
        ProductEvent.event_name,
        ProductEvent.event_timestamp,
        ProductEvent.feature,
        ProductEvent.platform,
    ).where(ProductEvent.product_id == product_id)

    if start_date:
        query = query.where(ProductEvent.event_timestamp >= _utc_midnight(start_date))
    if end_date:
        # include full end_date
        query = query.where(
            ProductEvent.event_timestamp < _utc_midnight(end_date + timedelta(days=1))
        )

    query = query.order_by(ProductEvent.event_timestamp.asc())
    return list(db.execute(query).all())


@router.get(
    "/overview",
    response_model=OverviewResponse,
)
def get_analytics_overview(
    product_id: UUID,
    start_date: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    _get_product_or_404(product_id, db)
    # Earlier events are needed for the rolling 7 and 30 day counts.
    events = _get_product_events(product_id, db, end_date=end_date)
    return metrics.compute_overview(
        product_id=str(product_id),
        events=events,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/activation",
    response_model=ActivationResponse,
)
def get_analytics_activation(
    product_id: UUID,
    signup_event: Optional[str] = Query(None, description="Defaults to the product's setting"),
    activation_event: Optional[str] = Query(None, description="Defaults to the product's setting"),
    attribution_window_days: int = Query(7, ge=1, le=90, description="Attribution window in days"),
    start_date: Optional[date] = Query(None, description="First signup date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Last signup date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    product = _get_product_or_404(product_id, db)
    events = _get_product_events(product_id, db)
    return metrics.compute_activation(
        product_id=str(product_id),
        events=events,
        signup_event=signup_event or product.signup_event,
        activation_event=activation_event or product.activation_event,
        attribution_window_days=attribution_window_days,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/features",
    response_model=FeatureAdoptionResponse,
)
def get_feature_adoption(
    product_id: UUID,
    start_date: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    _get_product_or_404(product_id, db)
    events = _get_product_events(product_id, db, start_date=start_date, end_date=end_date)
    return metrics.compute_feature_adoption(
        product_id=str(product_id),
        events=events,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/funnel",
    response_model=FunnelResponse,
)
def get_conversion_funnel(
    product_id: UUID,
    steps: Optional[str] = Query(
        None,
        description="Comma-separated ordered steps. Defaults to the product's event names",
    ),
    start_date: Optional[date] = Query(None, description="First entry date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Last entry date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    product = _get_product_or_404(product_id, db)
    steps_list = [s.strip() for s in (steps or "").split(",") if s.strip()]
    if not steps_list:
        steps_list = list(product.event_names)

    events = _get_product_events(product_id, db)
    return metrics.compute_funnel(
        product_id=str(product_id),
        events=events,
        steps=steps_list,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/retention",
    response_model=RetentionResponse,
)
def get_cohort_retention(
    product_id: UUID,
    days: Optional[str] = Query("1,3,7,14,30", description="Comma-separated Day-N retention intervals"),
    start_date: Optional[date] = Query(None, description="First cohort date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Last cohort date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    _get_product_or_404(product_id, db)
    days_list = [int(d.strip()) for d in (days or "").split(",") if d.strip().isdigit()]
    if not days_list:
        days_list = [1, 3, 7, 14, 30]

    events = _get_product_events(product_id, db)
    return metrics.compute_retention(
        product_id=str(product_id),
        events=events,
        retention_days=days_list,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/insights",
    response_model=InsightsResponse,
)
def get_product_insights(
    product_id: UUID,
    db: Session = Depends(get_db),
):
    """Problems found in all of the product's events, with the numbers behind them.

    The results are also kept in the insights and recommendations tables.
    """
    product = _get_product_or_404(product_id, db)
    names = product.event_names
    version = insights_version(product_id, names, db)
    result = compute_insights(
        str(product_id), _get_product_events(product_id, db), names
    )
    save_insights(product_id, result, version, db)
    return result


@router.get(
    "/event-names",
    response_model=list[EventCount],
)
def get_event_names(
    product_id: UUID,
    db: Session = Depends(get_db),
):
    """Every event name in the product's data, most people first."""
    _get_product_or_404(product_id, db)
    users = func.count(ProductEvent.user_id.distinct())
    rows = db.execute(
        select(ProductEvent.event_name, users)
        .where(ProductEvent.product_id == product_id)
        .group_by(ProductEvent.event_name)
        .order_by(users.desc(), ProductEvent.event_name)
        .limit(200)
    )
    return [EventCount(event_name=name, users=count) for name, count in rows]


@router.get(
    "/jobs",
    response_model=list[IngestionJobSummary],
    dependencies=[Depends(require_account)],  # file names and rejected rows
)
def get_product_ingestion_jobs(
    product_id: UUID,
    db: Session = Depends(get_db),
):
    _get_product_or_404(product_id, db)
    jobs = db.scalars(
        select(IngestionJob)
        .where(IngestionJob.product_id == product_id)
        .order_by(IngestionJob.created_at.desc())
        .limit(20)
    ).all()

    return [
        IngestionJobSummary(
            id=str(j.id),
            product_id=str(j.product_id),
            filename=j.filename,
            status=j.status,
            total_rows=j.total_rows,
            accepted_rows=j.accepted_rows,
            rejected_rows=j.rejected_rows,
            created_at=j.created_at,
            completed_at=j.completed_at,
            error_summary=j.error_summary,
        )
        for j in jobs
    ]
