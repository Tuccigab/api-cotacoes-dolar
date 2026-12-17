# Cotações do Dólar: API do Banco Central → PostgreSQL

Pipeline ETL em Python que extrai as cotações diárias do dólar da API pública do Banco Central do Brasil (SGS), trata os dados e carrega em um banco PostgreSQL de forma **incremental, retomável e idempotente**, com consultas SQL prontas para análise.

**Resultado:** 2.009 cotações diárias, de 01/10/2018 a 30/09/2026, carregadas em menos de 5 segundos, sem nenhuma duplicata, mesmo com execuções repetidas.

## Fluxo

```mermaid
flowchart LR
    A["API SGS<br/>Banco Central"] -->|JSON| B["extrai_api.py<br/>extração"]
    B --> C["carga.py<br/>transformação"]
    C -->|"INSERT ... ON CONFLICT"| D[("PostgreSQL<br/>cotacao_dolar")]
    D --> E["queries/<br/>consultas SQL"]
    M["main.py<br/>orquestrador"] -.-> B
    M -.-> C
    M -.->|"MAX(data)"| D
```

1. O `main.py` consulta a última data já salva no banco e calcula o que falta até o fim do período.
2. O `extrai_api.py` busca esse intervalo na API, em janelas anuais.
3. O `carga.py` converte os tipos, descarta registros inválidos e grava apenas as datas novas.
4. As consultas da pasta `queries/` analisam os dados carregados.

## Tecnologias

- **Python 3.11+** (desenvolvido e testado no 3.14), em ambiente virtual `venv`
- **requests**: consumo da API
- **pandas**: transformação dos dados
- **SQLAlchemy + psycopg 3**: conexão e carga no PostgreSQL
- **python-dotenv**: credenciais fora do código
- **logging**: registro no terminal e em arquivo
- **PostgreSQL 18** e **pgAdmin 4**
- **Jupyter** (no VS Code): exploração da API

## Decisões técnicas

| Decisão | Problema que evita |
|---|---|
| Chave primária na `data` + `INSERT ... ON CONFLICT DO NOTHING` | Duplicatas ao reprocessar: rodar uma ou mil vezes produz o mesmo banco |
| Retomada pela última data salva (`MAX(data)`) | Refazer o que já foi carregado; se a execução cair no meio, a próxima continua de onde parou |
| Carga em janelas anuais | Uma falha de rede perder anos de dados já baixados; cada janela é gravada assim que chega |
| `timeout` e retentativa com espera exponencial (respeitando o `Retry-After`) | Script travado para sempre e excesso de requisições a uma API pública |
| Retentativa também para HTTP 200 sem JSON válido | Falha momentânea **observada na prática**: a API às vezes responde "sucesso" com corpo vazio |
| HTTP 404 tratado como "sem cotação no período" | Erro em períodos só de fim de semana ou feriado, comportamento confirmado em teste |
| Validação do período antes de chamar a API | Erro do servidor ao pedir mais de 10 anos, limite da API desde março de 2025 |
| `Decimal` no Python e `NUMERIC(10,4)` no banco | Arredondamento de `float` em valores monetários |
| Data lida com formato explícito (`%d/%m/%Y`) | Interpretar `02/01` no padrão americano (1º de fevereiro) |
| Registros inválidos descartados e registrados no log | Uma linha ruim derrubar a carga inteira, ou ser ignorada em silêncio |
| Usuário de banco dedicado, dono apenas do banco `cotacoes` | Script com poder de superusuário; uma credencial vazada fica restrita a um banco |
| Credenciais no `.env`, fora do Git | Senha publicada no GitHub |

## Estrutura

```text
├── main.py                  # orquestrador: período, retomada e log em arquivo
├── extrai_api.py            # extração: requisição, validação e retentativa
├── carga.py                 # transformação e carga idempotente
├── db.py                    # conexão e criação da tabela
├── notebooks/
│   └── exploracao_api.ipynb # exploração da API antes da automação
├── queries/
│   ├── 00_validacao.sql     # total, período e conferência de duplicatas
│   ├── 01_media_mensal.sql  # média, mínima e máxima por mês
│   ├── 02_maior_cotacao_ano.sql
│   └── 03_variacao_diaria.sql
├── requirements.txt         # dependências com versões fixas
├── .env.example             # modelo das variáveis de ambiente
└── .gitignore
```

## Como rodar (Windows)

**Pré-requisitos:** Python 3.11+, PostgreSQL instalado e rodando, Git.

**1. Clonar e criar o ambiente virtual**

```powershell
git clone https://github.com/Tuccigab/api-cotacoes-dolar.git
cd api-cotacoes-dolar
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**2. Criar o usuário e o banco** (no pgAdmin ou psql, conectado como `postgres`, um comando por vez)

```sql
CREATE ROLE app_cotacoes WITH LOGIN PASSWORD 'escolha_uma_senha_forte';
CREATE DATABASE cotacoes OWNER app_cotacoes;
REVOKE CONNECT ON DATABASE cotacoes FROM PUBLIC;
```

**3. Configurar as credenciais**

```powershell
Copy-Item .env.example .env
```

Abra o `.env` e preencha `DB_PASSWORD` com a senha definida no passo 2.

**4. Rodar o pipeline**

```powershell
python main.py
```

- **Primeira execução:** carrega o período completo, janela por janela, e informa quantas linhas eram novas.
- **Execuções seguintes:** `Período completo ... Nada a fazer.`, sem chamar a API.

O log de cada execução fica em `logs/carga.log`.

**5. Explorar os dados:** abra os arquivos da pasta `queries/` no pgAdmin, conectado ao banco `cotacoes`, e execute.

Cada módulo também pode ser testado isoladamente: `python db.py`, `python extrai_api.py` e `python carga.py`.

## Testes realizados

| Teste | Resultado |
|---|---|
| Criar a tabela duas vezes seguidas | Sem erro (idempotente) |
| Extração de 2024 | 253 registros |
| Período só de fim de semana | API respondeu 404; tratado como 0 registros |
| Período acima de 10 anos | Barrado antes de chamar a API |
| Transformação com dados sujos (data inexistente, valor não numérico, data duplicada) | 3 de 4 descartados e registrados no log |
| Mesma carga duas vezes | 22 novas na 1ª, 0 na 2ª |
| Pipeline completo, duas execuções | 1.987 novas na 1ª, "nada a fazer" na 2ª |
| Conferência de duplicatas no banco | Nenhuma |

## Alguns resultados

Maior cotação de cada ano (`queries/02_maior_cotacao_ano.sql`):

| Ano | Dia | Cotação (R$) |
|---|---|---|
| 2018* | 01/10/2018 | 4,0273 |
| 2019 | 27/11/2019 | 4,2602 |
| 2020 | 14/05/2020 | 5,9372 |
| 2021 | 09/03/2021 | 5,8397 |
| 2022 | 06/01/2022 | 5,7042 |
| 2023 | 04/01/2023 | 5,4459 |
| 2024 | 27/12/2024 | 6,1991 |
| 2025 | 02/01/2025 | 6,2086 |
| 2026* | 02/01/2026 | 5,4372 |

\* Anos parciais: outubro a dezembro de 2018 e janeiro a setembro de 2026.

## Melhorias futuras

- Testes automatizados com `pytest`, simulando as respostas da API
- Migrações de esquema com Alembic
- Agendamento com o Agendador de Tarefas do Windows
- Containerização com Docker

## Fonte dos dados

Banco Central do Brasil, Sistema Gerenciador de Séries Temporais (SGS), série 1: taxa de câmbio livre, dólar americano (venda), diária. Dados abertos publicados sob a licença [Open Data Commons Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/).

## Autor

[Tuccigab](https://github.com/Tuccigab) 