"""Store original publication years without inventing a day and month.

Revision ID: 20261124_0028
Revises: 20261124_0027
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261124_0028"
down_revision: str | Sequence[str] | None = "20261124_0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "livro",
        sa.Column("ano_publicacao_original", sa.Integer(), nullable=True),
        schema="plataforma",
    )
    op.create_check_constraint(
        "ck_livro_ano_publicacao",
        "livro",
        "ano_publicacao_original IS NULL OR ano_publicacao_original BETWEEN 1 AND 9999",
        schema="plataforma",
    )


def downgrade() -> None:
    op.drop_constraint("ck_livro_ano_publicacao", "livro", schema="plataforma", type_="check")
    op.drop_column("livro", "ano_publicacao_original", schema="plataforma")
