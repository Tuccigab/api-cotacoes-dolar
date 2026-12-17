"""Orquestrador do pipeline: API do Banco Central → PostgreSQL, com carga retomável."""
import logging
import sys
import time
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from carga import carregar, transformar, ultima_data
from db import criar_tabelas, obter_engine
from extrai_api import ErroExtracao, buscar_cotacoes

# Período fechado do projeto
DATA_INICIO = date(2018, 10, 1)
DATA_FIM = date(2026, 9, 30)

PASTA_LOGS = Path(__file__).resolve().parent / "logs"

log = logging.getLogger("main")


def configurar_log() -> None:
    """Log no terminal e no arquivo logs/carga.log (acumula todas as execuções)."""
    PASTA_LOGS.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(PASTA_LOGS / "carga.log", encoding="utf-8"),
        ],
    )


def janelas_anuais(inicio: date, fim: date) -> list[tuple[date, date]]:
    """Quebra o período em janelas que não atravessam a virada do ano."""
    janelas = []
    atual = inicio
    while atual <= fim:
        fim_janela = min(date(atual.year, 12, 31), fim)
        janelas.append((atual, fim_janela))
        atual = fim_janela + timedelta(days=1)
    return janelas


def executar() -> int:
    """Calcula o que falta, busca, transforma e carga janela por janela."""
    cronometro = time.perf_counter()
    log.info("Início | período do projeto: %s a %s", DATA_INICIO, DATA_FIM)

    engine = obter_engine()
    try:
        criar_tabelas(engine)

        ultima = ultima_data(engine)
        if ultima is not None and ultima >= DATA_FIM:
            log.info("Período completo (última data salva: %s). Nada a fazer.", ultima)
            return 0

        if ultima is None:
            inicio = DATA_INICIO
        else:
            inicio = max(ultima + timedelta(days=1), DATA_INICIO)
        log.info("Última data salva: %s | buscando de %s a %s", ultima, inicio, DATA_FIM)

        janelas = janelas_anuais(inicio, DATA_FIM)
        total_novas = 0
        for numero, (de, ate) in enumerate(janelas, start=1):
            log.info("Janela %d/%d: %s a %s", numero, len(janelas), de, ate)
            df = transformar(buscar_cotacoes(de, ate))
            total_novas += carregar(engine, df)

        log.info(
            "Fim | %d linhas novas | última data salva: %s | %.1f s",
            total_novas, ultima_data(engine), time.perf_counter() - cronometro,
        )
        return 0
    finally:
        engine.dispose()


def main() -> int:
    configurar_log()
    try:
        return executar()
    except ErroExtracao:
        log.exception(
            "Falha na extração. O que já foi gravado está salvo; rode de novo para retomar."
        )
    except SQLAlchemyError:
        log.exception("Falha no banco de dados.")
    except Exception:
        log.exception("Erro inesperado.")
    return 1


if __name__ == "__main__":
    sys.exit(main())