"""Prévia de audiências e exportação do lote já conferido."""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from html import escape
from pathlib import Path
from unicodedata import normalize
from zipfile import BadZipFile, ZipFile

import openpyxl
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError
from openpyxl.utils.datetime import from_excel


COLUNAS = ("Advogado", "Prazo", "Hora", "Movimentação", "Cliente", "Outra Parte", "Num.Prc1")
FUSO = "America/Sao_Paulo"


class ErroPlanilha(ValueError):
    pass


def texto(valor):
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return " ".join(str(valor).split())


def normalizar(valor):
    return normalize("NFKC", texto(valor)).casefold()


@dataclass(frozen=True)
class Audiencia:
    linha: int
    advogado: str
    inicio: datetime
    movimento: str
    cliente: str
    outra_parte: str
    processo: str

    def evento(self, presencial):
        processo = normalizar(self.processo)
        if re.fullmatch(r"[0-9.\- ]+", processo):
            processo = re.sub(r"\D", "", processo)
        partes = f"{normalizar(self.outra_parte)}\x1f{normalizar(self.cliente)}"
        identidade = "\x1f".join((
            processo or partes, normalizar(self.movimento), self.inicio.isoformat(),
        ))
        modalidade = " PRESENCIAL" if presencial else ""
        prazos = (30, 120) if presencial else (30,)
        return {
            "id": "vlf" + sha256(identidade.encode("utf-8")).hexdigest(),
            "summary": f"{self.movimento.upper()}{modalidade} - {self.outra_parte} x {self.cliente} - {self.processo}",
            "description": escape(f"{self.movimento} - {self.cliente} - {self.outra_parte}"),
            "start": {"dateTime": self.inicio.isoformat(), "timeZone": FUSO},
            "end": {"dateTime": (self.inicio + timedelta(hours=1)).isoformat(), "timeZone": FUSO},
            "reminders": {
                "useDefault": False,
                "overrides": [{"method": "popup", "minutes": minutos} for minutos in prazos],
            },
        }


@dataclass(frozen=True)
class ProblemaLinha:
    linha: int
    advogado: str
    motivo: str


def _data(valor, epoca):
    if type(valor) in (int, float):
        valor = from_excel(valor, epoca)
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    valor = texto(valor)
    try:
        return datetime.fromisoformat(valor).date()
    except ValueError:
        return datetime.strptime(valor, "%d/%m/%Y").date()


def _hora(valor, epoca):
    if type(valor) in (int, float) and 0 <= valor < 1:
        valor = from_excel(valor, epoca)
    if isinstance(valor, datetime):
        valor = valor.time()
    if not isinstance(valor, time):
        entrada = texto(valor)
        if re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", entrada) is None:
            raise ValueError
        valor = time.fromisoformat(entrada.zfill(5 if len(entrada) < 6 else 8))
    return valor.replace(microsecond=0, tzinfo=None)


def ler_planilha(caminho):
    """Carrega a primeira aba e devolve registros e pendências por linha."""
    if Path(caminho).suffix.lower() != ".xlsx":
        raise ErroPlanilha("Selecione uma planilha no formato .xlsx.")
    if not openpyxl.xml.DEFUSEDXML:
        raise RuntimeError("A proteção de leitura de planilhas está indisponível.")
    try:
        with open(caminho, "rb") as origem:
            with ZipFile(origem) as pacote:
                if sum(item.file_size for item in pacote.infolist()) > 256 * 1024**2:
                    raise ErroPlanilha("A planilha excede o limite de leitura.")
            origem.seek(0)
            livro = openpyxl.load_workbook(origem, read_only=True, data_only=True, keep_links=False)
            try:
                return _ler_aba(livro)
            finally:
                livro.close()
    except (BadZipFile, KeyError, openpyxl.utils.exceptions.InvalidFileException):
        raise ErroPlanilha("O arquivo não é uma planilha .xlsx válida.") from None


def _ler_aba(livro):
    if not livro.worksheets:
        raise ErroPlanilha("A planilha não contém uma aba com audiências.")
    aba = livro.worksheets[0]
    aba.reset_dimensions()
    cabecalho = next(aba.iter_rows(min_row=1, max_row=1, max_col=512, values_only=True), ())
    titulos = tuple(map(normalizar, cabecalho))
    ausentes = [coluna for coluna in COLUNAS if normalizar(coluna) not in titulos]
    if ausentes:
        raise ErroPlanilha("Colunas obrigatórias ausentes: " + ", ".join(ausentes) + ".")
    repetidas = [coluna for coluna in COLUNAS if titulos.count(normalizar(coluna)) > 1]
    if repetidas:
        raise ErroPlanilha("Colunas com cabeçalhos repetidos: " + ", ".join(repetidas) + ".")
    indices = [titulos.index(normalizar(coluna)) for coluna in COLUNAS]
    audiencias, problemas = [], []
    linhas = aba.iter_rows(min_row=2, max_col=max(indices) + 1, values_only=True)
    for numero, valores in enumerate(linhas, 2):
        if numero > 100_000:
            raise ErroPlanilha("A planilha excede o limite de linhas.")
        advogado, prazo, hora, movimento, cliente, outra, processo = (valores[i] for i in indices)
        advogado = texto(advogado)
        if not advogado or normalizar(advogado).split()[0] in {"correspondente", "sem"}:
            continue
        try:
            inicio = datetime.combine(_data(prazo, livro.epoch), _hora(hora, livro.epoch))
            if not texto(movimento):
                problemas.append(ProblemaLinha(numero, advogado, "Movimentação ausente."))
                continue
        except (TypeError, ValueError, OverflowError):
            problemas.append(ProblemaLinha(numero, advogado, "Data ou hora inválida."))
            continue
        audiencias.append(Audiencia(numero, advogado, inicio, texto(movimento), texto(cliente),
                                    texto(outra), texto(processo)))
    return tuple(audiencias), tuple(problemas)


@dataclass(frozen=True)
class ResultadoExportacao:
    criados: int
    existentes: int
    falhas: tuple[tuple[int, str], ...]


def exportar(service, calendario, lote, progresso):
    if not lote:
        raise ValueError("Selecione ao menos uma audiência.")
    criados = existentes = 0
    falhas = []
    eventos = service.events()
    for indice, (audiencia, presencial) in enumerate(lote, 1):
        try:
            eventos.insert(calendarId=calendario, body=audiencia.evento(presencial)).execute()
        except HttpError as erro:
            codigo = erro.resp.status
            if codigo == 409 and any(isinstance(item, dict) and item.get("reason") == "duplicate"
                                     for item in (erro.error_details or ())):
                existentes += 1
            elif codigo in {403, 404}:
                falhas.append((audiencia.linha, f"Google Calendar retornou {codigo}. Confira o ID da agenda, "
                                                "a permissão da conta de serviço e se a API está ativa."))
            else:
                falhas.append((audiencia.linha, f"Google Calendar retornou o código {codigo}."))
        except RefreshError:
            falhas.extend((item.linha, "Confira se a chave JSON e a conta de serviço estão ativas.")
                          for item, _ in lote[indice - 1:])
            progresso(len(lote), len(lote))
            break
        except Exception:
            falhas.append((audiencia.linha, "Não foi possível confirmar o envio."))
        else:
            criados += 1
        progresso(indice, len(lote))
    return ResultadoExportacao(criados, existentes, tuple(falhas))
