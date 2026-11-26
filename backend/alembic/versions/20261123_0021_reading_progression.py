"""Add reading-time progression and prevent negative point balances.

Revision ID: 20261123_0021
Revises: 20261123_0020
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261123_0021"
down_revision: str | Sequence[str] | None = "20261123_0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE plataforma.movimento_pontos DROP CONSTRAINT IF EXISTS ck_movimento_motivo;
        ALTER TABLE plataforma.movimento_pontos
          DROP CONSTRAINT IF EXISTS movimento_pontos_motivo_check;
        ALTER TABLE plataforma.movimento_pontos ADD CONSTRAINT ck_movimento_motivo
          CHECK (motivo IN ('leitura', 'tempo_leitura', 'inatividade', 'ajuste'));
        ALTER TABLE plataforma.movimento_pontos ADD CONSTRAINT ck_movimento_tempo_leitura
          CHECK (motivo <> 'tempo_leitura' OR (id_livro IS NULL AND quantidade > 0));

        INSERT INTO plataforma.movimento_pontos (id_usuario, quantidade, motivo, chave_evento)
        SELECT id_usuario, -sum(quantidade), 'ajuste', 'progression:floor:' || id_usuario
        FROM plataforma.movimento_pontos GROUP BY id_usuario HAVING sum(quantidade) < 0
        ON CONFLICT (chave_evento) DO NOTHING;

        INSERT INTO plataforma.movimento_pontos (id_usuario, quantidade, motivo, chave_evento)
        SELECT id_usuario, floor(sum(tempo_ativo_segundos) / 600.0)::bigint,
               'tempo_leitura', 'reading-time:backfill:' || id_usuario
        FROM plataforma.sessao_leitura WHERE fim IS NOT NULL
        GROUP BY id_usuario HAVING sum(tempo_ativo_segundos) >= 600
        ON CONFLICT (chave_evento) DO NOTHING;

        INSERT INTO plataforma.nivel (nome, pontos_minimos, permite_publicar) VALUES
          ('Bronze', 6, false), ('Silver', 12, false), ('Gold', 24, true),
          ('Emerald', 36, true), ('Diamond', 48, true), ('Master', 66, true),
          ('Legend', 84, true)
        ON CONFLICT (pontos_minimos) DO UPDATE
          SET permite_publicar = EXCLUDED.permite_publicar;
        UPDATE plataforma.nivel SET permite_publicar = (pontos_minimos >= 24);

        CREATE FUNCTION plataforma.proteger_saldo_pontos() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE uid bigint; saldo numeric; diferenca bigint;
        BEGIN
          IF TG_OP = 'UPDATE' AND OLD.id_usuario <> NEW.id_usuario THEN
            RAISE EXCEPTION 'Cannot move point movements between users';
          END IF;
          uid := CASE WHEN TG_OP = 'DELETE' THEN OLD.id_usuario ELSE NEW.id_usuario END;
          PERFORM 1 FROM plataforma.usuario WHERE id_usuario = uid FOR UPDATE;
          SELECT coalesce(sum(quantidade), 0) INTO saldo
            FROM plataforma.movimento_pontos WHERE id_usuario = uid;
          diferenca := CASE WHEN TG_OP = 'INSERT' THEN NEW.quantidade
                            WHEN TG_OP = 'DELETE' THEN -OLD.quantidade
                            ELSE NEW.quantidade - OLD.quantidade END;
          IF saldo + diferenca < 0 THEN
            RAISE EXCEPTION 'Point balance cannot be negative' USING ERRCODE = '23514';
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER movimento_pontos_saldo_nao_negativo
          BEFORE INSERT OR UPDATE OR DELETE ON plataforma.movimento_pontos
          FOR EACH ROW EXECUTE FUNCTION plataforma.proteger_saldo_pontos();
    """)
    op.execute("""
        CREATE OR REPLACE VIEW plataforma.v_perfil_usuario AS
        SELECT u.id_usuario, u.nome_perfil, u.is_admin, u.status_bloqueado,
          greatest(coalesce(p.saldo, 0), 0) AS pontos_leitura, n.id_nivel, n.nome AS nivel,
          (EXISTS(SELECT 1 FROM plataforma.assinatura a
              WHERE a.id_usuario = u.id_usuario AND a.status = 'ativa'
                AND a.inicio <= CURRENT_TIMESTAMP AND a.fim > CURRENT_TIMESTAMP)
           OR EXISTS(SELECT 1 FROM plataforma.assinatura_membro am
              JOIN plataforma.assinatura a ON a.id_assinatura = am.id_assinatura
              WHERE am.id_usuario = u.id_usuario AND a.status = 'ativa'
                AND a.inicio <= CURRENT_TIMESTAMP AND a.fim > CURRENT_TIMESTAMP)) AS is_premium,
          NOT u.status_bloqueado AND (
            (greatest(coalesce(p.saldo, 0), 0) >= 24 AND coalesce(s.segundos, 0) >= 18000)
            OR EXISTS(SELECT 1 FROM plataforma.assinatura a
              WHERE a.id_usuario = u.id_usuario AND a.status = 'ativa'
                AND a.inicio <= CURRENT_TIMESTAMP AND a.fim > CURRENT_TIMESTAMP)
            OR EXISTS(SELECT 1 FROM plataforma.assinatura_membro am
              JOIN plataforma.assinatura a ON a.id_assinatura = am.id_assinatura
              WHERE am.id_usuario = u.id_usuario AND a.status = 'ativa'
                AND a.inicio <= CURRENT_TIMESTAMP AND a.fim > CURRENT_TIMESTAMP)
          ) AS pode_publicar,
          coalesce(s.segundos, 0) AS tempo_leitura_segundos,
          CASE WHEN greatest(coalesce(p.saldo, 0), 0) >= 84 THEN 8
               WHEN greatest(coalesce(p.saldo, 0), 0) >= 66 THEN 7
               WHEN greatest(coalesce(p.saldo, 0), 0) >= 48 THEN 6
               WHEN greatest(coalesce(p.saldo, 0), 0) >= 36 THEN 5
               WHEN greatest(coalesce(p.saldo, 0), 0) >= 24 THEN 4
               WHEN greatest(coalesce(p.saldo, 0), 0) >= 12 THEN 3
               WHEN greatest(coalesce(p.saldo, 0), 0) >= 6 THEN 2 ELSE 1 END AS numero_nivel
        FROM plataforma.usuario u
        LEFT JOIN (SELECT id_usuario, sum(quantidade) AS saldo
                   FROM plataforma.movimento_pontos GROUP BY id_usuario) p USING (id_usuario)
        LEFT JOIN (SELECT id_usuario, sum(tempo_ativo_segundos) AS segundos
                   FROM plataforma.sessao_leitura WHERE fim IS NOT NULL GROUP BY id_usuario) s
          USING (id_usuario)
        LEFT JOIN LATERAL (
          SELECT * FROM plataforma.nivel
          WHERE pontos_minimos <= greatest(coalesce(p.saldo, 0), 0)
            AND pontos_minimos IN (0, 6, 12, 24, 36, 48, 66, 84)
          ORDER BY pontos_minimos DESC LIMIT 1
        ) n ON true
    """)


def downgrade() -> None:
    raise RuntimeError("Reading points and level history must be preserved")
