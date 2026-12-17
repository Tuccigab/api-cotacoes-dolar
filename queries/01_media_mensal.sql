-- Média mensal da cotação do dólar, com mínima, máxima e dias com cotação no mês
SELECT DATE_TRUNC('month', data)::date AS mes,
       ROUND(AVG(valor), 4)            AS media,
       MIN(valor)                      AS minima,
       MAX(valor)                      AS maxima,
       COUNT(*)                        AS dias_com_cotacao
FROM cotacao_dolar
GROUP BY mes
ORDER BY mes;