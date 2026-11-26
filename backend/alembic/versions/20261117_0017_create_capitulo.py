"""Create chapter storage for in-app writing.

Revision ID: 20261117_0017
Revises: 20261117_0016
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261117_0017"
down_revision: str | Sequence[str] | None = "20261117_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
OWNERSHIP_MARKER = "alembic_20261117_0017_created_capitulo"


def upgrade() -> None:
    # The original chapter migration shared revision ID 20261117_0015 with
    # the Premium plan migration. Some databases may already have the table,
    # while others only recorded that shared version. Reconcile both safely.
    bind = op.get_bind()
    if sa.inspect(bind).has_table("capitulo", schema="plataforma"):
        return

    op.create_table(
        "capitulo",
        sa.Column(
            "id_capitulo",
            sa.BigInteger(),
            sa.Identity(always=True),
            primary_key=True,
        ),
        sa.Column("id_livro", sa.BigInteger(), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("titulo", sa.String(length=300), nullable=False),
        sa.Column("conteudo", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("versao", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("ordem > 0", name="ck_capitulo_ordem"),
        sa.CheckConstraint("length(trim(titulo)) > 0", name="ck_capitulo_titulo"),
        sa.CheckConstraint("versao > 0", name="ck_capitulo_versao"),
        sa.CheckConstraint(
            "octet_length(conteudo) <= 1048576", name="ck_capitulo_conteudo_tamanho"
        ),
        sa.ForeignKeyConstraint(["id_livro"], ["plataforma.livro.id_livro"], ondelete="CASCADE"),
        schema="plataforma",
    )
    op.create_index(
        "uq_capitulo_livro_ordem",
        "capitulo",
        ["id_livro", "ordem"],
        unique=True,
        schema="plataforma",
    )
    # Serialize chapter inserts per book so concurrent transactions cannot exceed
    # the 200 chapter limit after both independently observe a lower count.
    op.execute(
        """
        CREATE FUNCTION plataforma.verificar_limite_capitulos() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM 1 FROM plataforma.livro WHERE id_livro = NEW.id_livro FOR UPDATE;
            IF (SELECT count(*) FROM plataforma.capitulo WHERE id_livro = NEW.id_livro)
                >= 200 THEN
                RAISE EXCEPTION 'A book cannot have more than 200 chapters'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_capitulo_limite_por_livro
        BEFORE INSERT ON plataforma.capitulo
        FOR EACH ROW EXECUTE FUNCTION plataforma.verificar_limite_capitulos()
        """
    )
    # Record that this revision created the table. Databases upgraded from the
    # old duplicate 0015 revision already have capitulo and must retain it on
    # downgrade.
    op.create_table(
        OWNERSHIP_MARKER,
        sa.Column("id", sa.Boolean(), primary_key=True, server_default=sa.true()),
        schema="plataforma",
    )


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(OWNERSHIP_MARKER, schema="plataforma"):
        return
    if not sa.inspect(bind).has_table("capitulo", schema="plataforma"):
        op.drop_table(OWNERSHIP_MARKER, schema="plataforma")
        return
    op.execute("DROP TRIGGER IF EXISTS trg_capitulo_limite_por_livro ON plataforma.capitulo")
    op.execute("DROP FUNCTION IF EXISTS plataforma.verificar_limite_capitulos()")
    op.drop_index("uq_capitulo_livro_ordem", table_name="capitulo", schema="plataforma")
    op.drop_table("capitulo", schema="plataforma")
    op.drop_table(OWNERSHIP_MARKER, schema="plataforma")
