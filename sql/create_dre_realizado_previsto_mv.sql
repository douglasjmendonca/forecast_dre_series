-- Materialized View para DRE Realizado e Previsto
-- Melhor performance para consultas frequentes no BI
-- Atualize periodicamente com: REFRESH MATERIALIZED VIEW forecast.dre_realizado_previsto_mv;
-- Trabalha apenas com item_dre_novo (sem granularidade de conta)

CREATE MATERIALIZED VIEW IF NOT EXISTS forecast.dre_realizado_previsto_mv AS
WITH realizado AS (
    -- Dados realizados agregados por item_dre_novo
    SELECT
        make_date(t.ano, t.mes, 1) AS data_ref,
        UPPER(TRIM(i.item)) AS item_dre_novo,
        SUM(COALESCE(f.valor, 0)) AS valor_realizado,
        'REALIZADO'::VARCHAR(20) AS tipo_valor
    FROM controladoria.fato_dre AS f
    JOIN controladoria.dim_tempo AS t ON t.id_tempo = f.id_tempo
    JOIN controladoria.dim_itens AS i ON i.id_item = f.id_item
    GROUP BY
        make_date(t.ano, t.mes, 1),
        UPPER(TRIM(i.item))
),
previsto AS (
    -- Dados previstos (sempre no nível de item_dre_novo)
    SELECT
        date_trunc('month', fd.data_ref)::date AS data_ref,
        UPPER(TRIM(fd.item)) AS item_dre_novo,
        fd.valor_previsto,
        'PREVISTO'::VARCHAR(20) AS tipo_valor
    FROM forecast.forecast_dre_latest AS fd
)
SELECT
    COALESCE(r.data_ref, p.data_ref) AS data_ref,
    COALESCE(r.item_dre_novo, p.item_dre_novo) AS item_dre_novo,
    COALESCE(r.valor_realizado, 0) AS valor_realizado,
    COALESCE(p.valor_previsto, 0) AS valor_previsto,
    -- Campos calculados prontos para o BI
    COALESCE(p.valor_previsto, 0) - COALESCE(r.valor_realizado, 0) AS variacao_absoluta,
    CASE 
        WHEN COALESCE(r.valor_realizado, 0) != 0 
        THEN ((COALESCE(p.valor_previsto, 0) - COALESCE(r.valor_realizado, 0)) / ABS(r.valor_realizado)) * 100
        ELSE NULL
    END AS variacao_percentual,
    -- Flags para facilitar filtros no BI
    CASE WHEN r.valor_realizado IS NOT NULL THEN TRUE ELSE FALSE END AS tem_realizado,
    CASE WHEN p.valor_previsto IS NOT NULL THEN TRUE ELSE FALSE END AS tem_previsto,
    -- Tipo de linha para facilitar agregações
    CASE 
        WHEN r.valor_realizado IS NOT NULL AND p.valor_previsto IS NOT NULL THEN 'AMBOS'
        WHEN r.valor_realizado IS NOT NULL THEN 'REALIZADO'
        WHEN p.valor_previsto IS NOT NULL THEN 'PREVISTO'
        ELSE 'VAZIO'
    END AS tipo_linha
FROM realizado r
FULL OUTER JOIN previsto p 
    ON r.data_ref = p.data_ref 
    AND r.item_dre_novo = p.item_dre_novo;

-- Índices para melhorar performance
CREATE INDEX IF NOT EXISTS idx_dre_mv_data_ref ON forecast.dre_realizado_previsto_mv(data_ref);
CREATE INDEX IF NOT EXISTS idx_dre_mv_item ON forecast.dre_realizado_previsto_mv(item_dre_novo);
CREATE INDEX IF NOT EXISTS idx_dre_mv_tipo_linha ON forecast.dre_realizado_previsto_mv(tipo_linha);
CREATE INDEX IF NOT EXISTS idx_dre_mv_item_data ON forecast.dre_realizado_previsto_mv(item_dre_novo, data_ref);

-- Comentários
COMMENT ON MATERIALIZED VIEW forecast.dre_realizado_previsto_mv IS 'Materialized View de DRE Realizado e Previsto para melhor performance no BI. Trabalha apenas com item_dre_novo (sem granularidade de conta). Atualize com REFRESH MATERIALIZED VIEW.';
COMMENT ON COLUMN forecast.dre_realizado_previsto_mv.data_ref IS 'Data de referência (primeiro dia do mês)';
COMMENT ON COLUMN forecast.dre_realizado_previsto_mv.item_dre_novo IS 'Item da DRE (agregado, sem granularidade de conta)';
COMMENT ON COLUMN forecast.dre_realizado_previsto_mv.valor_realizado IS 'Valor realizado (agregado por item_dre_novo)';
COMMENT ON COLUMN forecast.dre_realizado_previsto_mv.valor_previsto IS 'Valor previsto';
COMMENT ON COLUMN forecast.dre_realizado_previsto_mv.variacao_absoluta IS 'Variação absoluta (Previsto - Realizado)';
COMMENT ON COLUMN forecast.dre_realizado_previsto_mv.variacao_percentual IS 'Variação percentual ((Previsto - Realizado) / |Realizado|) * 100';
COMMENT ON COLUMN forecast.dre_realizado_previsto_mv.tipo_linha IS 'Tipo: AMBOS, REALIZADO, PREVISTO ou VAZIO';
