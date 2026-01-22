# Integração DRE Realizado e Previsto para BI

Este documento explica como usar as views criadas para consumir DRE Realizado e Previsto no Power BI (ou outro BI), evitando cálculos complexos em DAX.

## Estrutura das Views

### 1. `forecast.dre_realizado_previsto` (View Principal)

View que unifica dados realizados e previstos com todos os campos calculados prontos.

**Colunas:**
- `data_ref`: Data de referência (primeiro dia do mês)
- `item_dre_novo`: Item da DRE (agregado, sem granularidade de conta)
- `valor_realizado`: Valor realizado (agregado por item_dre_novo)
- `valor_previsto`: Valor previsto
- `variacao_absoluta`: Variação absoluta (Previsto - Realizado)
- `variacao_percentual`: Variação percentual ((Previsto - Realizado) / |Realizado|) * 100
- `tem_realizado`: Flag booleana (TRUE se tem realizado)
- `tem_previsto`: Flag booleana (TRUE se tem previsto)
- `tipo_linha`: Tipo da linha ('AMBOS', 'REALIZADO', 'PREVISTO', 'VAZIO')

**Características:**
- Trabalha apenas no nível de **item_dre_novo** (sem granularidade de conta)
- Realizado é agregado por item_dre_novo
- Previsto também no nível de item_dre_novo
- Todos os cálculos já estão prontos, evitando DAX complexo

### 2. `forecast.dre_estruturada` (View Estruturada)

View com ordenação sugerida para uso no BI.

**Colunas adicionais:**
- `ordem_sugerida`: Ordem sugerida para exibição

**Uso:** Ideal para ordenar os itens da DRE no BI de forma consistente.

### 3. `forecast.dre_realizado_previsto_mv` (Materialized View)

Materialized view com a mesma estrutura de `dre_realizado_previsto`, mas com melhor performance.

**Uso:** Para consultas frequentes. Requer atualização periódica com:
```sql
REFRESH MATERIALIZED VIEW forecast.dre_realizado_previsto_mv;
```

## Criação das Views

### Opção 1: Views Normais (atualização automática)

```bash
python -m src.db.create_dre_views
```

### Opção 2: Materialized View (melhor performance)

```bash
# Criar a materialized view
python -m src.db.create_dre_views --mv

# Atualizar periodicamente (após novas previsões ou dados realizados)
python -m src.db.create_dre_views --refresh
```

## Uso no Power BI

### 1. Conectar ao Banco

1. No Power BI, vá em **Obter Dados** > **Banco de dados** > **PostgreSQL**
2. Configure a conexão com seu banco
3. Selecione a view `forecast.dre_realizado_previsto` ou `forecast.dre_estruturada`

### 2. Estrutura de Tabelas no Power BI

#### Tabela Principal: `dre_realizado_previsto`

Importe diretamente da view. Todos os cálculos já estão prontos.

#### Tabela de Metadados (Opcional): `dim_item_dre_meta`

Se você já tem uma tabela `dim_item_dre_meta` no banco com:
- `item_dre_novo`
- `ordem`
- `direcao`
- `is_calc`
- `has_drill`

Você pode criar um relacionamento:
- `dre_realizado_previsto[item_dre_novo]` → `dim_item_dre_meta[item_dre_novo]`

### 3. Medidas Simples no DAX

Como os cálculos já estão na view, você só precisa de medidas simples:

```dax
// Valor Realizado (já está na view, mas pode criar medida para filtros)
Valor Realizado = SUM(dre_realizado_previsto[valor_realizado])

// Valor Previsto (já está na view)
Valor Previsto = SUM(dre_realizado_previsto[valor_previsto])

// Variação Absoluta (já está na view)
Variação Absoluta = SUM(dre_realizado_previsto[variacao_absoluta])

// Variação Percentual (já está na view)
Variação Percentual = AVERAGE(dre_realizado_previsto[variacao_percentual])

// Filtro para mostrar apenas meses com ambos (Realizado e Previsto)
Filtro Ambos = 
CALCULATE(
    [Valor Realizado],
    FILTER(
        dre_realizado_previsto,
        dre_realizado_previsto[tipo_linha] = "AMBOS"
    )
)
```

### 4. Ordenação no Power BI

Se usar `dre_estruturada`:

1. Use `ordem_sugerida` para ordenar os itens da DRE
2. Ou use `ordem` da `dim_item_dre_meta` se existir no banco
3. A view trabalha apenas no nível de `item_dre_novo` (sem hierarquia de conta)

### 5. Visualização Similar à DRE Atual

Para criar uma tabela similar à sua DRE atual:

1. **Colunas:**
   - `item_dre_novo` (ordenado por `ordem_sugerida` se usar `dre_estruturada`)
   - `valor_realizado` (formatado como moeda)
   - `valor_previsto` (formatado como moeda)
   - `variacao_absoluta` (formatado como moeda, com cores condicionais)
   - `variacao_percentual` (formatado como percentual, com cores condicionais)

2. **Filtros:**
   - `data_ref` (slicer de data)
   - `tipo_linha` (para mostrar apenas 'AMBOS', ou 'REALIZADO' + 'PREVISTO')

**Nota:** A view trabalha apenas no nível de `item_dre_novo` (sem granularidade de conta)

3. **Formatação Condicional:**
   - Variação Absoluta: Verde se positivo, Vermelho se negativo
   - Variação Percentual: Verde se positivo, Vermelho se negativo

### 6. Exemplo de Query M no Power Query

Se preferir usar Power Query para transformações adicionais:

```m
let
    Source = PostgreSQL.Database("seu_servidor", "seu_banco"),
    forecast_schema = Source{[Schema="forecast"]}[Data],
    dre_table = forecast_schema{[Name="dre_realizado_previsto"]}[Data],
    // Filtros opcionais
    FilteredRows = Table.SelectRows(dre_table, each [tipo_linha] = "AMBOS" or [tipo_linha] = "REALIZADO" or [tipo_linha] = "PREVISTO"),
    // Ordenação
    SortedRows = Table.Sort(FilteredRows,{{"data_ref", Order.Descending}, {"item_dre_novo", Order.Ascending}})
in
    SortedRows
```

## Comparação com Abordagem Anterior

### Antes (com DAX complexo):
- Cálculos de variação em DAX
- Lógica de união de tabelas em DAX
- Risco de erros de cálculo
- Performance dependente de cálculos em tempo real

### Agora (com views):
- ✅ Cálculos já prontos no banco
- ✅ Estrutura unificada
- ✅ Menos DAX, mais simples
- ✅ Melhor performance (especialmente com materialized view)
- ✅ Validação centralizada no banco

## Manutenção

### Atualização da Materialized View

Se usar a materialized view, atualize após:
- Novas previsões geradas
- Novos dados realizados inseridos
- Atualizações mensais

**Automatização sugerida:**
- Adicione ao pipeline de previsão
- Ou crie um job agendado no banco

### Monitoramento

Verifique periodicamente:
- Quantidade de linhas com `tipo_linha = 'AMBOS'` (deve aumentar ao longo do tempo)
- Linhas com `tipo_linha = 'PREVISTO'` (meses futuros)
- Performance das consultas no BI

## Exemplos de Consultas SQL

### Consultar DRE completa para um mês específico

```sql
SELECT 
    item_dre_novo,
    valor_realizado,
    valor_previsto,
    variacao_absoluta,
    variacao_percentual
FROM forecast.dre_realizado_previsto
WHERE data_ref = '2025-11-01'
  AND tipo_linha IN ('AMBOS', 'REALIZADO', 'PREVISTO')
ORDER BY item_dre_novo;
```

### Comparar previsão vs realizado para itens específicos

```sql
SELECT 
    item_dre_novo,
    data_ref,
    valor_realizado,
    valor_previsto,
    variacao_absoluta,
    variacao_percentual
FROM forecast.dre_realizado_previsto
WHERE item_dre_novo IN ('RECEITA BRUTA DE SERVIÇOS', 'EBITDA', 'RESULTADO LÍQUIDO DO EXERCÍCIO')
  AND tipo_linha = 'AMBOS'
ORDER BY data_ref DESC, item_dre_novo;
```

### Estatísticas de acurácia do modelo

```sql
SELECT 
    item_dre_novo,
    COUNT(*) AS total_comparacoes,
    AVG(ABS(variacao_percentual)) AS mape_medio,
    AVG(variacao_absoluta) AS viés_medio
FROM forecast.dre_realizado_previsto
WHERE tipo_linha = 'AMBOS'
  AND valor_realizado != 0
GROUP BY item_dre_novo
ORDER BY mape_medio;
```
