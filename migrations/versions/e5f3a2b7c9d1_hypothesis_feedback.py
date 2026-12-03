"""hypothesis feedback table

Revision ID: e5f3a2b7c9d1
Revises: d4e2f1a6b8c0
Create Date: 2026-12-02 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5f3a2b7c9d1"
down_revision: str | Sequence[str] | None = "d4e2f1a6b8c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "hypothesis_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hypothesis_id", sa.Uuid(), nullable=False),
        sa.Column("verdict", sa.String(length=16), nullable=False),
        sa.Column("author", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["hypothesis_id"], ["hypotheses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    # Una sola valoracion por hipotesis (RF-13): el segundo intento devuelve 409.
    op.create_index(
        "ux_hypothesis_feedback_hypothesis",
        "hypothesis_feedback",
        ["hypothesis_id"],
        unique=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ux_hypothesis_feedback_hypothesis", table_name="hypothesis_feedback")
    op.drop_table("hypothesis_feedback")
