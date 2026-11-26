"""Track the last day evaluated for reading inactivity.

Revision ID: 20261123_0022
Revises: 20261123_0021
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261123_0022"
down_revision: str | Sequence[str] | None = "20261123_0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "usuario", sa.Column("inatividade_verificada_ate", sa.Date(), nullable=True),
        schema="plataforma",
    )
    # Existing users start the new policy today; prior days used another rule.
    op.execute("""
        UPDATE plataforma.usuario
        SET inatividade_verificada_ate = (CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::date - 1
        WHERE inatividade_verificada_ate IS NULL
    """)


def downgrade() -> None:
    raise RuntimeError("Reading inactivity history must be preserved")
