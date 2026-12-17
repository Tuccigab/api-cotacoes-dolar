"""Extração das cotações do dólar (série 1 do SGS/Banco Central)."""
import logging
import time
from datetime import date

import requests

log = logging.getLogger(__name__)

URL_SERIE = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
CODIGO_DOLAR = 1
CABECALHOS = {"User-Agent": "ApiCotacoes/1.0 (projeto de estudo em Python)"}
TIMEOUT_SEGUNDOS = 30
MAX_TENTATIVAS = 5
ESPERA_BASE_SEGUNDOS = 2
LIMITE_ANOS = 10
STATUS_RETENTAVEIS = {429, 500, 502, 503, 504}


class ErroExtracao(Exception):
    """Falha definitiva ao buscar dados na API."""


def _somar_anos(dia: date, anos: int) -> date:
    """Soma anos a uma data, tratando 29/02 em ano não bissexto."""
    try:
        return dia.replace(year=dia.year + anos)
    except ValueError:
        return dia.replace(year=dia.year + anos, day=28)


def _validar_periodo(data_inicial: date, data_final: date) -> None:
    """Confere se o período é aceito pela API antes de gastar uma requisição."""
    if data_inicial > data_final:
        raise ValueError(
            f"data_inicial ({data_inicial}) é posterior à data_final ({data_final})."
        )
    if data_final > _somar_anos(data_inicial, LIMITE_ANOS):
        raise ValueError(
            f"Período de {data_inicial} a {data_final} passa de {LIMITE_ANOS} anos, "
            "limite da API do Banco Central."
        )


def _segundos_de_espera(resposta: requests.Response | None, tentativa: int) -> float:
    """Usa o Retry-After do servidor, se houver; senão, espera exponencial."""
    if resposta is not None:
        retry_after = resposta.headers.get("Retry-After", "")
        if retry_after.isdigit():
            return float(retry_after)
    return ESPERA_BASE_SEGUNDOS * 2 ** (tentativa - 1)


def _descrever_corpo_invalido(resposta: requests.Response) -> str:
    """Resumo da resposta para o log, quando um HTTP 200 não traz JSON válido."""
    return (
        "HTTP 200 sem JSON válido "
        f"(Content-Type: {resposta.headers.get('Content-Type')}, "
        f"{len(resposta.text)} caracteres, início: {resposta.text[:80]!r})"
    )


def buscar_cotacoes(data_inicial: date, data_final: date) -> list[dict]:
    """Busca as cotações do dólar entre duas datas (inclusive).

    Retorna a lista crua da API: [{"data": "dd/mm/aaaa", "valor": "x.xxxx"}, ...].
    Retorna lista vazia se não houver cotação no período (ex.: fim de semana).
    """
    _validar_periodo(data_inicial, data_final)

    url = URL_SERIE.format(codigo=CODIGO_DOLAR)
    params = {
        "formato": "json",
        "dataInicial": data_inicial.strftime("%d/%m/%Y"),
        "dataFinal": data_final.strftime("%d/%m/%Y"),
    }

    motivo = ""
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        resposta = None
        try:
            resposta = requests.get(
                url, params=params, headers=CABECALHOS, timeout=TIMEOUT_SEGUNDOS
            )
        except (requests.ConnectionError, requests.Timeout) as erro:
            motivo = f"falha de rede ({erro.__class__.__name__})"
        else:
            status = resposta.status_code

            if status == 200:
                try:
                    dados = resposta.json()
                except requests.JSONDecodeError:
                    # Visto na prática: a API às vezes responde 200 com corpo vazio
                    # ou quebrado, e a mesma chamada funciona logo depois.
                    motivo = _descrever_corpo_invalido(resposta)
                else:
                    if not isinstance(dados, list):
                        raise ErroExtracao(
                            f"Formato inesperado na resposta: {str(dados)[:200]}"
                        )
                    log.info(
                        "API: %d registros entre %s e %s.",
                        len(dados), data_inicial, data_final,
                    )
                    return dados

            elif status == 404:
                log.warning(
                    "API sem dados entre %s e %s (HTTP 404).", data_inicial, data_final
                )
                return []

            elif status in STATUS_RETENTAVEIS:
                motivo = f"HTTP {status}"

            else:
                raise ErroExtracao(
                    f"HTTP {status} não recuperável: {resposta.text[:200]}"
                )

        if tentativa == MAX_TENTATIVAS:
            break

        espera = _segundos_de_espera(resposta, tentativa)
        log.warning(
            "Tentativa %d/%d falhou: %s. Nova tentativa em %.0f s.",
            tentativa, MAX_TENTATIVAS, motivo, espera,
        )
        time.sleep(espera)

    raise ErroExtracao(f"API indisponível após {MAX_TENTATIVAS} tentativas ({motivo}).")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    # Teste 1: período normal (esperado: 253 registros)
    cotacoes = buscar_cotacoes(date(2024, 1, 1), date(2024, 12, 31))
    log.info("Teste 1 | primeiro: %s | último: %s", cotacoes[0], cotacoes[-1])

    # Teste 2: só sábado e domingo (esperado: 0 registros)
    vazio = buscar_cotacoes(date(2024, 10, 5), date(2024, 10, 6))
    log.info("Teste 2 | registros no fim de semana: %d", len(vazio))

    # Teste 3: período acima de 10 anos (esperado: erro de validação, sem chamar a API)
    try:
        buscar_cotacoes(date(2010, 1, 1), date(2024, 12, 31))
    except ValueError as erro:
        log.info("Teste 3 | validação funcionou: %s", erro)