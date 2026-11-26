"""Add genres for reference works.

Revision ID: 20261123_0020
Revises: 20261120_0019
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261123_0020"
down_revision: str | Sequence[str] | None = "20261120_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GENRES = [
    ("dictionaries", "Dictionaries", 21),
    ("catalogs", "Catalogs", 22),
    ("manuals-guides", "Manuals & Guides", 23),
]
RULES = {
    "dictionaries": ["dictionaries", "dictionary"],
    "catalogs": ["catalogs", "catalogues"],
    "manuals-guides": ["handbooks, manuals", "manuals --", "style manuals"],
}


def upgrade() -> None:
    conn = op.get_bind()
    for slug, name, order in GENRES:
        conn.execute(
            sa.text("""
                INSERT INTO plataforma.genero_canonico (slug, nome, ordem_exibicao, ativo)
                SELECT :slug, :name, :order, true
                WHERE NOT EXISTS (
                    SELECT 1 FROM plataforma.genero_canonico
                    WHERE lower(slug) = lower(:slug) OR lower(nome) = lower(:name)
                )
            """),
            {"slug": slug, "name": name, "order": order},
        )
        for pattern in RULES[slug]:
            conn.execute(
                sa.text("""
                    INSERT INTO plataforma.regra_genero_canonico
                        (id_genero_canonico, tipo, padrao, peso, prioridade, ativo)
                    SELECT g.id_genero_canonico, 'contains', :pattern, 1.0, 100, true
                    FROM plataforma.genero_canonico g
                    WHERE lower(g.slug) = lower(:slug)
                      AND NOT EXISTS (
                          SELECT 1 FROM plataforma.regra_genero_canonico r
                          WHERE r.id_genero_canonico = g.id_genero_canonico
                            AND r.tipo = 'contains' AND r.padrao = :pattern
                      )
                """),
                {"slug": slug, "pattern": pattern},
            )


def downgrade() -> None:
    # Preserve genres and user preferences that may already reference them.
    pass
