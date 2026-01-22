SELECT
  make_date(t.ano, t.mes, 1)               AS data_ref,
  UPPER(TRIM(r.nome_regional))             AS regional,
  UPPER(TRIM(i.item))                      AS item_dre_novo,
  UPPER(TRIM(c.conta))                     AS conta,
  SUM(COALESCE(f.valor, 0))                AS valor
FROM controladoria.fato_dre            AS f
JOIN controladoria.dim_tempo           AS t  ON t.id_tempo    = f.id_tempo
JOIN controladoria.dim_contas          AS c  ON c.id_conta    = f.id_conta
JOIN controladoria.dim_itens           AS i  ON i.id_item     = f.id_item
JOIN controladoria.dim_regional_cidade AS rc ON rc.id_regcid  = f.id_regcid
JOIN controladoria.dim_regionais       AS r  ON r.id_regional = rc.id_regional
GROUP BY
  make_date(t.ano, t.mes, 1),
  UPPER(TRIM(r.nome_regional)),
  UPPER(TRIM(i.item)),
  UPPER(TRIM(c.conta))
ORDER BY
  data_ref,
  regional,
  item_dre_novo,
  conta;
