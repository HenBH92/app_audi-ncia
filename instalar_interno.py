"""Instala o app e a conta VLF a partir do mesmo executável de distribuição interna."""

import os
import subprocess
import sys
from pathlib import Path
from tkinter import messagebox

from app_info import APP_ID, APP_NOME, ARQUIVO_CONTA_SERVICO, recurso
from persistencia import gravar_bytes_atomico


def instalar(destino):
    chave = recurso(ARQUIVO_CONTA_SERVICO).read_bytes()
    setup = recurso(f"{APP_ID}-win-Setup.exe")
    ambiente = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.run([str(setup), "--silent", "--installto", str(destino)], env=ambiente, check=True)
    aplicativo = destino / "AgendaAudiencias.exe"
    if not aplicativo.is_file() or not (destino / "current" / aplicativo.name).is_file():
        raise OSError("Instalação incompleta")
    gravar_bytes_atomico(destino / ARQUIVO_CONTA_SERVICO, chave)
    return aplicativo


if __name__ == "__main__":
    silencioso = "--silent" in sys.argv[1:]
    try:
        aplicativo = instalar(Path(os.environ["LOCALAPPDATA"]) / APP_ID)
        if not silencioso:
            os.startfile(aplicativo)
    except (KeyError, OSError, subprocess.SubprocessError):
        if not silencioso:
            messagebox.showerror(APP_NOME, "Não foi possível concluir a instalação. Procure o suporte do VLF.")
        raise SystemExit(1) from None
