"""Allow unknown publication dates instead of the Gutenberg import placeholder.

Revision ID: 20261124_0027
Revises: 20261124_0026
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261124_0027"
down_revision: str | Sequence[str] | None = "20261124_0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "livro", "data_publicacao", existing_type=sa.Date(), nullable=True, schema="plataforma"
    )
    # Only the default assigned by the legacy Gutenberg importer is removed.
    op.execute(
        "UPDATE plataforma.livro SET data_publicacao = NULL "
        "WHERE gutenberg_id IS NOT NULL AND data_publicacao = DATE '2000-01-01'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE plataforma.livro SET data_publicacao = DATE '2000-01-01' "
        "WHERE data_publicacao IS NULL"
    )
    op.alter_column(
        "livro", "data_publicacao", existing_type=sa.Date(), nullable=False, schema="plataforma"
    )
