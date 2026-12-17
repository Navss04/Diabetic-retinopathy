"""Add output_type and regression_score to predictions table.

Revision ID: 0002_prediction_ordinal_fields
Revises: 0001_initial_schema
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_prediction_ordinal_fields"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("predictions") as batch_op:
        batch_op.add_column(
            sa.Column(
                "output_type",
                sa.String(length=32),
                nullable=False,
                server_default="categorical",
            )
        )
        batch_op.add_column(
            sa.Column("regression_score", sa.Float(), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("predictions") as batch_op:
        batch_op.drop_column("regression_score")
        batch_op.drop_column("output_type")
