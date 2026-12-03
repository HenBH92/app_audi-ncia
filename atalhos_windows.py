"""Mantém o ícone da Agenda nos atalhos instalados pelo Velopack."""

import logging
import sys
from pathlib import Path

from app_info import APP_NOME, recurso


def atualizar_icone_atalhos():
    from pywintypes import com_error
    from win32com.client import Dispatch
    from win32com.shell import shell, shellcon

    executavel = Path(sys.executable)
    icone = recurso("vlf_icon.ico")
    if not icone.is_file():
        return
    try:
        windows = Dispatch("WScript.Shell")
    except com_error:
        logging.warning("Não foi possível acessar os atalhos do Windows.")
        return

    for local in ("Desktop", "Programs"):
        try:
            pasta = windows.SpecialFolders(local)
            if not pasta:
                continue
            arquivo = Path(pasta) / f"{APP_NOME}.lnk"
            if not arquivo.is_file():
                continue
            atalho = windows.CreateShortcut(str(arquivo))
            if Path(atalho.TargetPath) != executavel:
                continue
            origem, _, indice = atalho.IconLocation.rpartition(",")
            if origem and (Path(origem) != executavel or indice.strip() != "0"):
                continue
            atalho.IconLocation = f"{icone},0"
            atalho.Save()
            shell.SHChangeNotify(shellcon.SHCNE_UPDATEITEM, shellcon.SHCNF_PATHW, str(arquivo), None)
        except (com_error, OSError):
            logging.warning("Não foi possível atualizar o ícone do atalho da Agenda.")
