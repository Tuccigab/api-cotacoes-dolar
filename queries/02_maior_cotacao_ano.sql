-- Maior cotação de cada ano e o dia em que ela aconteceu
-- (2018 e 2026 são anos parciais: out-dez/2018 e jan-set/2026)
WITH ranking AS (
    SELECT EXTRACT(YEAR FROM data)::int AS ano,
           data,
           valor,
           ROW_NUMBER() OVER (
               PARTITION BY EXTRACT(YEAR FROM data)
               ORDER BY valor DESC, data
           ) AS posicao
    FROM cotacao_dolar
)
SELECT ano,
       data  AS dia_da_maxima,
       valor AS maior_cotacao
FROM ranking
WHERE posicao = 1
ORDER BY ano;