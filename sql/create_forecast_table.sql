-- Tabela para armazenar previsões de DRE
-- Mantém histórico completo de todas as previsões para comparação com realizados

-- Cria o schema se não existir
CREATE SCHEMA IF NOT EXISTS forecast;

-- Cria a tabela no schema forecast
CREATE TABLE IF NOT EXISTS forecast.forecast_dre (
    id SERIAL PRIMARY KEY,
    data_ref DATE NOT NULL,                    -- Data de referência (primeiro dia do mês previsto)
    item VARCHAR(500) NOT NULL,                -- Nome do item DRE
    valor_previsto NUMERIC(18, 2) NOT NULL,   -- Valor previsto
    modelo VARCHAR(100) NOT NULL,              -- Nome do modelo usado para a previsão
    data_previsao TIMESTAMP NOT NULL,          -- Timestamp de quando a previsão foi feita
    data_ultima_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- Última atualização do registro
    CONSTRAINT uk_forecast_item_data UNIQUE (item, data_ref, data_previsao)
);

-- Índices para melhorar performance de consultas
CREATE INDEX IF NOT EXISTS idx_forecast_data_ref ON forecast.forecast_dre(data_ref);
CREATE INDEX IF NOT EXISTS idx_forecast_item ON forecast.forecast_dre(item);
CREATE INDEX IF NOT EXISTS idx_forecast_data_previsao ON forecast.forecast_dre(data_previsao);
CREATE INDEX IF NOT EXISTS idx_forecast_item_data_ref ON forecast.forecast_dre(item, data_ref);

-- Comentários para documentação
COMMENT ON TABLE forecast.forecast_dre IS 'Armazena previsões de valores DRE por item e mês, mantendo histórico completo';
COMMENT ON COLUMN forecast.forecast_dre.data_ref IS 'Data de referência do mês previsto (sempre dia 1)';
COMMENT ON COLUMN forecast.forecast_dre.item IS 'Nome do item DRE (item_dre_novo)';
COMMENT ON COLUMN forecast.forecast_dre.valor_previsto IS 'Valor previsto para o mês';
COMMENT ON COLUMN forecast.forecast_dre.modelo IS 'Nome do modelo de previsão utilizado';
COMMENT ON COLUMN forecast.forecast_dre.data_previsao IS 'Timestamp de quando a previsão foi gerada';
COMMENT ON COLUMN forecast.forecast_dre.data_ultima_atualizacao IS 'Timestamp da última atualização do registro';
