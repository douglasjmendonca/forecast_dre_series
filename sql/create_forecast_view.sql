-- View para facilitar consulta das previsões mais recentes
-- Para cada item e mês, retorna a previsão mais recente feita antes ou no mês

CREATE OR REPLACE VIEW forecast.forecast_dre_latest AS
SELECT DISTINCT ON (item, data_ref)
    id,
    data_ref,
    item,
    valor_previsto,
    modelo,
    data_previsao,
    data_ultima_atualizacao
FROM forecast.forecast_dre
ORDER BY item, data_ref, data_previsao DESC;

-- Comentário
COMMENT ON VIEW forecast.forecast_dre_latest IS 'Retorna a previsão mais recente para cada item e mês';
