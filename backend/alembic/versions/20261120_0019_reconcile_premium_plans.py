"""Reconcile Premium plans for databases affected by the old duplicate 0015 ID.

Revision ID: 20261120_0019
Revises: 20261120_0018
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261120_0019"
down_revision: str | Sequence[str] | None = "20261120_0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO plataforma.plano
          (nome, preco, moeda, periodicidade, ativo, tier, max_members, requires_adult_holder)
        VALUES
          ('LivrUSP Premium Individual', 9.90, 'BRL', 'mensal', true,
           'individual', 1, false)
        ON CONFLICT (nome) DO UPDATE SET
          preco = EXCLUDED.preco, moeda = EXCLUDED.moeda,
          periodicidade = EXCLUDED.periodicidade, ativo = EXCLUDED.ativo,
          tier = EXCLUDED.tier, max_members = EXCLUDED.max_members,
          requires_adult_holder = EXCLUDED.requires_adult_holder
        """
    )
    op.execute(
        """
        INSERT INTO plataforma.plano
          (nome, preco, moeda, periodicidade, ativo, tier, max_members, requires_adult_holder)
        VALUES
          ('LivrUSP Premium Family and Friends', 29.90, 'BRL', 'mensal', true,
           'family_and_friends', 4, true)
        ON CONFLICT (nome) DO UPDATE SET
          preco = EXCLUDED.preco, moeda = EXCLUDED.moeda,
          periodicidade = EXCLUDED.periodicidade, ativo = EXCLUDED.ativo,
          tier = EXCLUDED.tier, max_members = EXCLUDED.max_members,
          requires_adult_holder = EXCLUDED.requires_adult_holder
        """
    )


def downgrade() -> None:
    # Preserve plan and subscription history.
    pass
