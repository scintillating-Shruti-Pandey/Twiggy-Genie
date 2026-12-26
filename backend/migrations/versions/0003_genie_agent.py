"""Add owner-scoped Genie conversations and internal MCP client.

Revision ID: 0003_genie_agent
Revises: 0002_price_band
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_genie_agent"
down_revision = "0002_price_band"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "genie_conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("pending_preview", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("revision", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("active_request_id", sa.Uuid(), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("revision >= 0", name="ck_genie_conversations_revision"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_genie_conversations_user_id", "genie_conversations", ["user_id"], unique=False)
    op.execute(
        sa.text(
            "INSERT INTO oauth_clients (id, client_name, metadata_json) "
            "VALUES ('twiggy-genie-internal', 'Twiggy Genie internal MCP client', '{\"kind\":\"first_party_agent\"}'::jsonb)"
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM oauth_clients WHERE id = 'twiggy-genie-internal'"))
    op.drop_index("ix_genie_conversations_user_id", table_name="genie_conversations")
    op.drop_table("genie_conversations")
