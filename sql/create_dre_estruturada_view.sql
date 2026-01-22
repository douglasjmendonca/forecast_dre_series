-- View estruturada de DRE similar à estrutura do BI
-- Trabalha apenas com item_dre_novo (sem granularidade de conta)
-- Pronta para consumo direto no BI, evitando cálculos complexos em DAX

CREATE OR REPLACE VIEW forecast.dre_estruturada AS
SELECT
    data_ref,
    item_dre_novo,
    valor_realizado,
    valor_previsto,
    variacao_absoluta,
    variacao_percentual,
    tipo_linha,
    tem_realizado,
    tem_previsto,
    -- Ordem sugerida (pode ser ajustada com dim_item_dre_meta se existir)
    ROW_NUMBER() OVER (
        PARTITION BY data_ref 
        ORDER BY item_dre_novo
    ) AS ordem_sugerida
FROM forecast.dre_realizado_previsto;

-- Comentários
COMMENT ON VIEW forecast.dre_estruturada IS 'View estruturada de DRE com item_dre_novo, pronta para consumo no BI. Trabalha apenas no nível de item (sem granularidade de conta)';
COMMENT ON COLUMN forecast.dre_estruturada.ordem_sugerida IS 'Ordem sugerida para exibição (pode ser sobrescrita por dim_item_dre_meta)';
