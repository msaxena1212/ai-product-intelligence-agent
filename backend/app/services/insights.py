from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.analytics.insights import INSIGHT_TYPES, RULES_VERSION
from app.models import IngestionJob, Insight, Product, Recommendation
from app.schemas.analytics import InsightsResponse


def insights_version(product_id: UUID, db: Session) -> str:
    """Changes when events are imported or the rules change."""
    imports = db.scalar(
        select(func.count())
        .select_from(IngestionJob)
        .where(IngestionJob.product_id == product_id)
    )
    return f"{RULES_VERSION}-{imports}"


def save_insights(
    product_id: UUID, result: InsightsResponse, version: str, db: Session
) -> None:
    """Replace the product's saved rule-based insights, unless they are current."""
    saved = select(Insight).where(
        Insight.product_id == product_id, Insight.insight_type.in_(INSIGHT_TYPES)
    )

    def is_current() -> bool:
        versions = [(row.evidence or {}).get("version") for row in db.scalars(saved)]
        return versions == [version] * len(result.insights)

    if is_current():
        return

    # Lock the product so two requests can't both save. The lock must be the
    # first statement of a new transaction, or the check would read old data.
    db.rollback()
    if db.scalar(select(Product.id).where(Product.id == product_id).with_for_update()):
        # If more was imported meanwhile, the next request saves newer results.
        if insights_version(product_id, db) == version and not is_current():
            old_ids = [row.id for row in db.scalars(saved)]
            db.execute(
                delete(Recommendation).where(Recommendation.insight_id.in_(old_ids))
            )
            db.execute(delete(Insight).where(Insight.id.in_(old_ids)))
            for item in result.insights:
                insight = Insight(
                    product_id=product_id,
                    title=item.title,
                    description=item.description,
                    insight_type=item.insight_type,
                    severity=item.severity,
                    evidence={**item.evidence.model_dump(), "version": version},
                )
                db.add(insight)
                db.flush()
                db.add(
                    Recommendation(
                        product_id=product_id,
                        insight_id=insight.id,
                        **item.recommendation.model_dump(),
                    )
                )
    db.commit()
