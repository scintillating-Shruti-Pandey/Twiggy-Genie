"""Allow one cart to contain multiple distinct dishes.

Revision ID: 0004_cart_items_composite_pk
Revises: 0003_genie_agent
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_cart_items_composite_pk"
down_revision = "0003_genie_agent"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("cart_items_pkey", "cart_items", type_="primary")
    op.drop_constraint("uq_cart_items_cart_dish", "cart_items", type_="unique")
    op.create_primary_key("cart_items_pkey", "cart_items", ["cart_id", "dish_id"])


def downgrade() -> None:
    bind = op.get_bind()
    has_multi_item_cart = bind.scalar(
        sa.text(
            "SELECT EXISTS ("
            "SELECT 1 FROM cart_items GROUP BY cart_id HAVING COUNT(*) > 1"
            ")"
        )
    )
    if has_multi_item_cart:
        raise RuntimeError("Cannot downgrade cart_items primary key while any cart contains multiple dishes")

    op.drop_constraint("cart_items_pkey", "cart_items", type_="primary")
    op.create_primary_key("cart_items_pkey", "cart_items", ["cart_id"])
    op.create_unique_constraint("uq_cart_items_cart_dish", "cart_items", ["cart_id", "dish_id"])
