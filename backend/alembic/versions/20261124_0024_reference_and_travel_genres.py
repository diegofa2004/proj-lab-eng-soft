"""Add genres for encyclopedias, travel writing, and periodicals.

Revision ID: 20261124_0024
Revises: 20261123_0023
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261124_0024"
down_revision: str | Sequence[str] | None = "20261123_0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GENRES = [
    ("encyclopedias", "Encyclopedias", 24, ("encyclopedias", "encyclopaedias")),
    ("travel-writing", "Travel Writing", 25, ("description and travel", "travel writing")),
    ("periodicals", "Periodicals", 26, ("periodicals",)),
]


def upgrade() -> None:
    conn = op.get_bind()
    for slug, name, order, patterns in GENRES:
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
        for pattern in patterns:
            conn.execute(
                sa.text("""
                    INSERT INTO plataforma.regra_genero_canonico
                        (id_genero_canonico, tipo, padrao, peso, prioridade, ativo)
                    SELECT g.id_genero_canonico, 'contains', :pattern, 1.0, 100, true
                    FROM plataforma.genero_canonico g
                    WHERE g.slug = :slug
                      AND NOT EXISTS (
                          SELECT 1 FROM plataforma.regra_genero_canonico r
                          WHERE r.id_genero_canonico = g.id_genero_canonico
                            AND r.tipo = 'contains' AND r.padrao = :pattern
                      )
                """),
                {"slug": slug, "pattern": pattern},
            )


def downgrade() -> None:
    # Existing catalog records and user preferences may reference these genres.
    pass
