"""add event names to products

Revision ID: a41c7e90b2d5
Revises: e0dc3d4676de

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a41c7e90b2d5'
down_revision: Union[str, Sequence[str], None] = 'e0dc3d4676de'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = {
    'signup_event': 'signup_completed',
    'activation_event': 'project_created',
    'usage_event': 'feature_used',
}


def upgrade() -> None:
    for name, default in COLUMNS.items():
        op.add_column(
            'products',
            sa.Column(name, sa.String(length=255), server_default=default, nullable=False),
        )


def downgrade() -> None:
    for name in reversed(COLUMNS):
        op.drop_column('products', name)
