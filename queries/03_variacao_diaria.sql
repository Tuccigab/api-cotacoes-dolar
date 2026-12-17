-- Variação dia a dia: diferença e variação percentual em relação ao dia útil anterior
WITH com_anterior AS (
    SELECT data,
           valor,
           LAG(valor) OVER (ORDER BY data) AS valor_anterior
    FROM cotacao_dolar
)
SELECT data,
       valor,
       valor_anterior,
       valor - valor_anterior                        AS variacao,
       ROUND((valor / valor_anterior - 1) * 100, 2) AS variacao_pct
FROM com_anterior
ORDER BY data;