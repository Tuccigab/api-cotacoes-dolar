"""Transformação dos dados da API e carga no PostgreSQL."""
import logging
from datetime import date
from decimal import Decimal, InvalidOperation

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

log = logging.getLogger(__name__)

SQL_ULTIMA_DATA = "SELECT MAX(data) FROM cotacao_dolar;"
SQL_CONTAR = "SELECT COUNT(*) FROM cotacao_dolar;"
SQL_INSERIR = """
INSERT INTO cotacao_dolar (data, valor)
VALUES (:data, :valor)
ON CONFLICT (data) DO NOTHING;
"""


def _para_decimal(valor) -> Decimal | None:
    """Converte o texto da API em Decimal exato; devolve None se for inválido."""
    try:
        resultado = Decimal(str(valor))
    except (InvalidOperation, TypeError):
        return None
    return resultado if resultado.is_finite() else None


def transformar(registros: list[dict]) -> pd.DataFrame:
    """Converte a lista crua da API em DataFrame limpo: data (date) e valor (Decimal)."""
    bruto = pd.DataFrame(registros, columns=["data", "valor"])
    total = len(bruto)
    if total == 0:
        log.info("Transformação: nenhum registro recebido.")
        return bruto

    df = bruto.copy()
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y", errors="coerce").dt.date
    df["valor"] = df["valor"].map(_para_decimal)

    invalidos = df["data"].isna() | df["valor"].isna()
    if invalidos.any():
        log.warning(
            "Descartando %d registro(s) inválido(s): %s",
            invalidos.sum(), bruto[invalidos].to_dict("records"),
        )
        df = df[~invalidos]

    duplicados = df["data"].duplicated(keep="last")
    if duplicados.any():
        log.warning("Descartando %d data(s) duplicada(s).", duplicados.sum())
        df = df[~duplicados]

    df = df.sort_values("data").reset_index(drop=True)
    log.info("Transformação: %d de %d registros válidos.", len(df), total)
    return df


def ultima_data(engine: Engine) -> date | None:
    """Última data já salva na tabela, ou None se a tabela estiver vazia."""
    with engine.connect() as conn:
        return conn.execute(text(SQL_ULTIMA_DATA)).scalar()


def carregar(engine: Engine, df: pd.DataFrame) -> int:
    """Insere as cotações ignorando datas já existentes. Retorna quantas linhas eram novas."""
    if df.empty:
        log.info("Carga: nada a inserir.")
        return 0

    linhas = df[["data", "valor"]].to_dict("records")
    with engine.begin() as conn:
        antes = conn.execute(text(SQL_CONTAR)).scalar_one()
        conn.execute(text(SQL_INSERIR), linhas)
        depois = conn.execute(text(SQL_CONTAR)).scalar_one()

    novas = depois - antes
    log.info(
        "Carga: %d recebidas, %d novas, %d já existiam.",
        len(linhas), novas, len(linhas) - novas,
    )
    return novas


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    # Importados só para o teste: o carga.py em si não depende deles
    from db import criar_tabelas, obter_engine
    from extrai_api import buscar_cotacoes

    # Teste 1: transformação com dados sujos e fictícios (não usa API nem banco)
    sujos = [
        {"data": "03/01/2000", "valor": "1.1111"},
        {"data": "03/01/2000", "valor": "1.1111"},  # data duplicada
        {"data": "31/02/2000", "valor": "2.2222"},  # data que não existe
        {"data": "04/01/2000", "valor": "abc"},     # valor que não é número
    ]
    limpo = transformar(sujos)
    log.info("Teste 1 | sobrou: %s", limpo.to_dict("records"))

    # Testes 2 e 3: carga real de outubro/2018 (início do período do projeto), duas vezes
    engine = obter_engine()
    try:
        criar_tabelas(engine)
        log.info("Última data antes: %s", ultima_data(engine))

        df = transformar(buscar_cotacoes(date(2018, 10, 1), date(2018, 10, 31)))
        novas_1 = carregar(engine, df)
        novas_2 = carregar(engine, df)
        log.info("Teste 2 | 1ª carga: %d novas", novas_1)
        log.info("Teste 3 | 2ª carga: %d novas", novas_2)

        log.info("Última data depois: %s", ultima_data(engine))
    finally:
        engine.dispose()