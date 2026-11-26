"""Mark the reviewed titles as adult and add their catalog genre.

Revision ID: 20261126_0029
Revises: 20261124_0028
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261126_0029"
down_revision: str | Sequence[str] | None = "20261124_0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "livro",
        sa.Column("is_adult", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema="plataforma",
    )
    op.execute("""
        INSERT INTO plataforma.genero_canonico (slug, nome, descricao, ordem_exibicao, ativo)
        SELECT 'adult-18-plus', '18+', 'Books classified for readers aged 18 and over.', 999, true
        WHERE NOT EXISTS (
            SELECT 1 FROM plataforma.genero_canonico WHERE lower(slug)='adult-18-plus'
        )
    """)
    op.execute("""
        UPDATE plataforma.livro SET is_adult = true
        WHERE gutenberg_id IN (30254, 27827, 601, 4300, 79, 63469, 76178, 78102, 57641)
    """)
    op.execute("""
        INSERT INTO plataforma.livro_genero_canonico
            (id_livro, id_genero_canonico, confianca, origem, principal)
        SELECT l.id_livro, g.id_genero_canonico, 1.0, 'manual', false
        FROM plataforma.livro l CROSS JOIN plataforma.genero_canonico g
        WHERE l.is_adult AND g.slug='adult-18-plus'
        ON CONFLICT (id_livro, id_genero_canonico) DO NOTHING
    """)


def downgrade() -> None:
    op.execute(
        "DELETE FROM plataforma.livro_genero_canonico WHERE id_genero_canonico IN "
        "(SELECT id_genero_canonico FROM plataforma.genero_canonico WHERE slug='adult-18-plus')"
    )
    op.execute("DELETE FROM plataforma.genero_canonico WHERE slug='adult-18-plus'")
    op.drop_column("livro", "is_adult", schema="plataforma")
