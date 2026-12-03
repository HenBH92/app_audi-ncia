"""Consulta, download e aplicação das atualizações do aplicativo."""
import logging
import re
import sys
from dataclasses import dataclass

from app_info import APP_ID, REPO_URL

INTERVALO_MS = 4 * 60 * 60 * 1000
log = logging.getLogger(__name__)


class NaoInstalado(RuntimeError):
    pass


def criar_gerenciador():
    if not getattr(sys, "frozen", False):
        raise NaoInstalado("As atualizações estão disponíveis na versão instalada do programa.")
    import velopack
    try:
        gerente = velopack.UpdateManager(
            velopack.GithubSource(REPO_URL, prerelease=False),
            velopack.UpdateOptions(AllowVersionDowngrade=False, MaximumDeltasBeforeFallback=-1),
        )
        if gerente.get_is_portable() or gerente.get_app_id() != APP_ID:
            raise NaoInstalado("Instale o programa pelo instalador para receber atualizações.")
        return gerente
    except NaoInstalado:
        raise
    except Exception as erro:
        raise NaoInstalado("Não foi possível identificar a instalação do programa.") from erro


def mensagem_amigavel(erro: Exception) -> str:
    """Só culpa a conexão quando o servidor não chegou a responder."""
    if isinstance(erro, NaoInstalado):
        return str(erro)
    if "http status" in str(erro).lower():
        return ("O servidor de atualizações respondeu, mas não há versão publicada para este programa. "
                "Avise o suporte.")
    return "Não foi possível consultar atualizações. Confira sua conexão e tente novamente."


def _versao_estavel(texto):
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", texto):
        return None
    return tuple(map(int, texto.split(".")))


@dataclass
class NovaVersao:
    versao: str
    notas: str
    pacote: object
    baixada: bool = False


class ServicoAtualizacao:
    """Chamadas de rede são síncronas; o controlador as executa fora do Tkinter."""

    def __init__(self, fabrica=criar_gerenciador):
        self.fabrica = fabrica
        self._gerente = None

    @property
    def gerente(self):
        if self._gerente is None:
            self._gerente = self.fabrica()
        return self._gerente

    def _nova(self, pacote, baixada=False):
        alvo = pacote if baixada else pacote.TargetFullRelease
        versao = _versao_estavel(alvo.Version)
        atual = _versao_estavel(self.gerente.get_current_version())
        if (not versao or not atual or versao <= atual or alvo.PackageId != APP_ID
                or (not baixada and pacote.IsDowngrade)):
            return None
        return NovaVersao(alvo.Version, alvo.NotesMarkdown or "Melhorias e correções.", pacote, baixada)

    def verificar(self):
        pendente = self.gerente.get_update_pending_restart()
        nova_pendente = self._nova(pendente, True) if pendente else None
        try:
            info = self.gerente.check_for_updates()
        except Exception:
            if nova_pendente is None:
                raise
            log.info("Consulta indisponível; usando pacote já baixado.", exc_info=True)
            info = None
        nova = self._nova(info) if info else None
        if nova_pendente and (nova is None or _versao_estavel(nova_pendente.versao) >= _versao_estavel(nova.versao)):
            nova = nova_pendente
        return nova

    def baixar(self, nova, progresso=None):
        if not nova.baixada:
            self.gerente.download_updates(nova.pacote, progress_callback=progresso)
            nova.baixada = True

    def preparar_instalacao(self, nova):
        if not nova.baixada:
            raise RuntimeError("A atualização ainda não terminou de baixar.")
        self.gerente.wait_exit_then_apply_updates(nova.pacote, silent=True, restart=True)
