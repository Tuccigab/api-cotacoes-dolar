"""Conexão com o PostgreSQL e criação das tabelas do projeto."""
import logging
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

log = logging.getLogger(__name__)

VARIAVEIS_OBRIGATORIAS = ["DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"]

DDL_COTACAO_DOLAR = """
CREATE TABLE IF NOT EXISTS cotacao_dolar (
    data        DATE          PRIMARY KEY,
    valor       NUMERIC(10,4) NOT NULL,
    inserido_em TIMESTAMPTZ   NOT NULL DEFAULT now()
);
"""


def obter_engine() -> Engine:
    """Cria o engine do SQLAlchemy a partir das variáveis do .env."""
    load_dotenv()

    faltando = [v for v in VARIAVEIS_OBRIGATORIAS if not os.getenv(v)]
    if faltando:
        raise RuntimeError(f"Variáveis ausentes no .env: {', '.join(faltando)}")

    url = URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT")),
        database=os.getenv("DB_NAME"),
    )
    return create_engine(url, pool_pre_ping=True)


def criar_tabelas(engine: Engine) -> None:
    """Cria as tabelas do projeto. Pode rodar quantas vezes quiser (idempotente)."""
    with engine.begin() as conn:
        conn.execute(text(DDL_COTACAO_DOLAR))
    log.info("Tabela cotacao_dolar verificada/criada.")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    engine = None
    try:
        engine = obter_engine()
        criar_tabelas(engine)
    except Exception:
        log.exception("Falha ao criar as tabelas.")
        raise SystemExit(1)
    finally:
        if engine is not None:
            engine.dispose()