"""add accounts and login sessions

Revision ID: c58e1f3a9d70
Revises: a41c7e90b2d5

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.database.types import UTCDateTime


revision: str = 'c58e1f3a9d70'
down_revision: Union[str, Sequence[str], None] = 'a41c7e90b2d5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_OPTIONS = {
    'mysql_charset': 'utf8mb4',
    'mysql_collate': 'utf8mb4_bin',
}


def upgrade() -> None:
    op.create_table(
        'accounts',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('created_at', UTCDateTime(), server_default=sa.func.now(6), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
        **TABLE_OPTIONS,
    )
    op.create_table(
        'login_sessions',
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('expires_at', UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('token_hash'),
        **TABLE_OPTIONS,
    )
    op.create_index(
        op.f('ix_login_sessions_account_id'), 'login_sessions', ['account_id'], unique=False
    )


def downgrade() -> None:
    op.drop_table('login_sessions')
    op.drop_table('accounts')
