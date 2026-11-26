"""Persist local semantic vectors for catalog books.

Revision ID: 20261120_0018
Revises: 20261117_0017
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261120_0018"
down_revision: str | Sequence[str] | None = "20261117_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "book_embedding",
        sa.Column("id_livro", sa.BigInteger(), nullable=False),
        sa.Column("model_id", sa.String(length=160), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding", sa.JSON(), nullable=False),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["id_livro"], ["plataforma.livro.id_livro"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id_livro", "model_id"),
        schema="plataforma",
    )


def downgrade() -> None:
    op.drop_table("book_embedding", schema="plataforma")
