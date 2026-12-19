"""add email_tokens.created_at (verification resend cooldown)

Additive and non-destructive: a single NULLable column. Existing rows keep NULL, which the application treats as
"issued long ago". No data is modified or removed. Safe to run against a production database.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('email_tokens', schema=None) as batch_op:
        batch_op.add_column(sa.Column('created_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('email_tokens', schema=None) as batch_op:
        batch_op.drop_column('created_at')
