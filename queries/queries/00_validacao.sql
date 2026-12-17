-- Validação da carga: total de linhas, primeira e última data
SELECT COUNT(*)  AS total_linhas,
       MIN(data) AS primeira_data,
       MAX(data) AS ultima_data
FROM cotacao_dolar;

-- Conferência de duplicatas: deve retornar zero linhas
SELECT data, COUNT(*) AS ocorrencias
FROM cotacao_dolar
GROUP BY data
HAVING COUNT(*) > 1;