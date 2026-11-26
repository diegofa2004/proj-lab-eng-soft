"""Record reading seconds by UTC day for inactivity calculations.

Revision ID: 20261123_0023
Revises: 20261123_0022
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261123_0023"
down_revision: str | Sequence[str] | None = "20261123_0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "leitura_diaria",
        sa.Column("id_usuario", sa.BigInteger(), nullable=False),
        sa.Column("data_referencia", sa.Date(), nullable=False),
        sa.Column("tempo_ativo_segundos", sa.BigInteger(), nullable=False, server_default="0"),
        sa.CheckConstraint("tempo_ativo_segundos >= 0", name="ck_leitura_diaria_tempo"),
        sa.ForeignKeyConstraint(
            ["id_usuario"], ["plataforma.usuario.id_usuario"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id_usuario", "data_referencia"),
        schema="plataforma",
    )
    # Preserve time already registered today before the new counter was introduced.
    op.execute("""
        INSERT INTO plataforma.leitura_diaria (id_usuario, data_referencia, tempo_ativo_segundos)
        SELECT id_usuario, (inicio AT TIME ZONE 'UTC')::date, sum(tempo_ativo_segundos)
        FROM plataforma.sessao_leitura
        WHERE (inicio AT TIME ZONE 'UTC')::date = (CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::date
          AND (fim IS NULL OR (fim AT TIME ZONE 'UTC')::date = (inicio AT TIME ZONE 'UTC')::date)
        GROUP BY id_usuario, (inicio AT TIME ZONE 'UTC')::date
    """)


def downgrade() -> None:
    raise RuntimeError("Daily reading history must be preserved")
