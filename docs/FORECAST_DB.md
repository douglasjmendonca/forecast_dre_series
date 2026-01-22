# Sistema de Previsões no Banco de Dados

Este documento explica como funciona o sistema de armazenamento de previsões no banco de dados.

## Visão Geral

O sistema armazena todas as previsões geradas pelo modelo de forecast, mantendo histórico completo para comparação com valores realizados. Isso permite analisar a performance do modelo ao longo do tempo.

## Estrutura do Banco

As tabelas e views são criadas no schema `forecast`.

### Tabela `forecast.forecast_dre`

Armazena todas as previsões com as seguintes colunas:

- `id`: Chave primária (SERIAL)
- `data_ref`: Data de referência do mês previsto (sempre dia 1)
- `item`: Nome do item DRE (item_dre_novo)
- `valor_previsto`: Valor previsto para o mês
- `modelo`: Nome do modelo de previsão utilizado
- `data_previsao`: Timestamp de quando a previsão foi gerada
- `data_ultima_atualizacao`: Timestamp da última atualização do registro

**Constraint única**: `(item, data_ref, data_previsao)` - evita duplicatas exatas.

### View `forecast.forecast_dre_latest`

View que retorna a previsão mais recente para cada combinação de item e mês.

## Inicialização

Para criar a tabela e a view no banco de dados, execute:

```bash
python -m src.db.init_forecast_db
```

Ou importe e execute:

```python
from src.db.init_forecast_db import init_forecast_database
init_forecast_database()
```

## Funcionamento

### Fluxo de Previsão

1. **Primeira execução** (ex: dados até outubro 2025):
   - Modelo prevê: novembro, dezembro, janeiro, fevereiro, março, abril
   - Todas as previsões são salvas no banco com `data_previsao` = timestamp atual

2. **Atualização** (ex: agora temos realizado de novembro):
   - Modelo prevê: dezembro, janeiro, fevereiro, março, abril, maio
   - A previsão de novembro (feita anteriormente) é **mantida** no histórico
   - Novas previsões são inseridas para os meses futuros
   - Isso permite comparar a previsão de novembro com o realizado

### Lógica de Histórico

A função `save_forecasts_with_history_logic` implementa a seguinte lógica:

- Identifica o último mês com dados históricos
- Para cada mês previsto:
  - Se já existe uma previsão feita **antes** daquele mês, ela é mantida
  - Se não existe ou a existente foi feita depois, insere/atualiza
- Isso garante que previsões de meses que agora têm realizado sejam preservadas

## Consultas Úteis

### Previsões mais recentes para um item

```sql
SELECT *
FROM forecast.forecast_dre_latest
WHERE item = 'RECEITA BRUTA DE SERVIÇOS'
ORDER BY data_ref;
```

### Histórico completo de previsões para um mês específico

```sql
SELECT *
FROM forecast.forecast_dre
WHERE item = 'RECEITA BRUTA DE SERVIÇOS'
  AND data_ref = '2025-11-01'
ORDER BY data_previsao DESC;
```

### Comparar previsões com realizados (exemplo)

```sql
-- Previsão feita antes do mês ter realizado
SELECT f.data_ref, f.item, f.valor_previsto, f.data_previsao
FROM forecast.forecast_dre f
WHERE f.item = 'RECEITA BRUTA DE SERVIÇOS'
  AND f.data_ref = '2025-11-01'
  AND f.data_previsao < f.data_ref
ORDER BY f.data_previsao DESC
LIMIT 1;
```

## Integração com o Pipeline

O salvamento de previsões é feito automaticamente na função `step_forecast` do pipeline:

```python
from src.pipeline.series_pipeline import step_forecast

# Gera previsões e salva automaticamente no banco
forecast_path = step_forecast(item_name="RECEITA BRUTA DE SERVIÇOS", horizon=6)
```

O status do salvamento é registrado no metadata JSON gerado.

## Manutenção

### Limpeza de previsões antigas

Para remover previsões muito antigas (opcional):

```python
from src.db.forecast_db import cleanup_old_forecasts

# Remove previsões com mais de 12 meses
deleted = cleanup_old_forecasts(item="RECEITA BRUTA DE SERVIÇOS", keep_months=12)
```

## Notas Importantes

1. **Histórico completo**: Todas as previsões são mantidas. Não há exclusão automática de previsões antigas.

2. **Performance**: A tabela tem índices em `data_ref`, `item`, `data_previsao` e `(item, data_ref)` para otimizar consultas.

3. **Integridade**: A constraint única `(item, data_ref, data_previsao)` garante que não haja duplicatas exatas.

4. **Timezone**: Todas as datas são armazenadas em UTC.
