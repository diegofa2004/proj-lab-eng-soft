"""Add friendship requests with a single row per pair.

Revision ID: 20261124_0026
Revises: 20261124_0025
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261124_0026"
down_revision: str | Sequence[str] | None = "20261124_0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "amizade",
        sa.Column("id_amizade", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "usuario_menor",
            sa.BigInteger(),
            sa.ForeignKey("plataforma.usuario.id_usuario", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "usuario_maior",
            sa.BigInteger(),
            sa.ForeignKey("plataforma.usuario.id_usuario", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "solicitante",
            sa.BigInteger(),
            sa.ForeignKey("plataforma.usuario.id_usuario", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("usuario_menor", "usuario_maior", name="uq_amizade_par"),
        sa.CheckConstraint("usuario_menor < usuario_maior", name="ck_amizade_ordem"),
        sa.CheckConstraint(
            "solicitante IN (usuario_menor, usuario_maior)", name="ck_amizade_solicitante"
        ),
        sa.CheckConstraint("status IN ('pending', 'accepted')", name="ck_amizade_status"),
        schema="plataforma",
    )
    op.create_index("ix_amizade_usuario_menor", "amizade", ["usuario_menor"], schema="plataforma")
    op.create_index("ix_amizade_usuario_maior", "amizade", ["usuario_maior"], schema="plataforma")


def downgrade() -> None:
    op.drop_table("amizade", schema="plataforma")
