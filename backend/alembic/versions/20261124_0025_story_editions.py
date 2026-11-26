"""Link writing drafts and their publication editions.

Revision ID: 20261124_0025
Revises: 20261124_0024
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261124_0025"
down_revision: str | Sequence[str] | None = "20261124_0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "livro", sa.Column("id_historia", sa.BigInteger(), nullable=True), schema="plataforma"
    )
    op.create_foreign_key(
        "fk_livro_historia",
        "livro",
        "livro",
        ["id_historia"],
        ["id_livro"],
        source_schema="plataforma",
        referent_schema="plataforma",
        ondelete="RESTRICT",
    )
    op.execute("""
        UPDATE plataforma.livro AS livro SET id_historia = livro.id_livro
        WHERE EXISTS (SELECT 1 FROM plataforma.capitulo c WHERE c.id_livro = livro.id_livro)
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_historia_publicacao_ativa
        ON plataforma.livro (id_historia)
        WHERE id_historia IS NOT NULL AND status_publicacao = 'publicado'
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_historia_rascunho_ativo
        ON plataforma.livro (id_historia)
        WHERE id_historia IS NOT NULL AND status_publicacao = 'rascunho'
    """)


def downgrade() -> None:
    raise RuntimeError("Story edition links and reading history must be preserved")
