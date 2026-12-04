"""schedule_from and agent_body_html

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04 12:09:53.928581
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('campaigns', sa.Column('schedule_from', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.add_column('messages', sa.Column('agent_body_html', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('messages', 'agent_body_html')
    op.drop_column('campaigns', 'schedule_from')
