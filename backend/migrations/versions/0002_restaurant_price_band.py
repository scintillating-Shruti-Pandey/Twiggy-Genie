"""Preserve the dataset's structured restaurant price band.

Revision ID: 0002_price_band
Revises: 0001_initial
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_price_band"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("restaurants", sa.Column("price_band", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_restaurants_price_band",
        "restaurants",
        "price_band IS NULL OR price_band >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_restaurants_price_band", "restaurants", type_="check")
    op.drop_column("restaurants", "price_band")
