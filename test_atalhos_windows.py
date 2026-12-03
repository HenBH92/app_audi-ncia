import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app_info import APP_NOME
from atalhos_windows import atualizar_icone_atalhos


@unittest.skipUnless(sys.platform == "win32", "Atalhos do Windows")
class AtalhosWindowsTest(unittest.TestCase):
    def test_atualiza_icone_padrao_sem_alterar_atalho_personalizado(self):
        from win32com.shell import shell, shellcon

        executavel = Path(r"C:\Agenda\current\AgendaAudiencias.exe")
        icone = executavel.parent / "_internal" / "vlf_icon.ico"
        desktop = Path(r"C:\Perfil\Desktop") / f"{APP_NOME}.lnk"
        padrao = Mock(TargetPath=str(executavel), IconLocation=f"{executavel},0")
        personalizado = Mock(TargetPath=str(executavel), IconLocation=r"C:\Perfil\outro.ico,0")
        windows = Mock()
        windows.SpecialFolders.side_effect = [str(desktop.parent), r"C:\Perfil\Programs"]
        windows.CreateShortcut.side_effect = [padrao, personalizado]

        with (
            patch("atalhos_windows.sys.executable", str(executavel)),
            patch("atalhos_windows.recurso", return_value=icone),
            patch.object(Path, "is_file", return_value=True),
            patch("win32com.client.Dispatch", return_value=windows),
            patch.object(shell, "SHChangeNotify") as notificar,
        ):
            atualizar_icone_atalhos()

        self.assertEqual(padrao.IconLocation, f"{icone},0")
        padrao.Save.assert_called_once_with()
        personalizado.Save.assert_not_called()
        notificar.assert_called_once_with(shellcon.SHCNE_UPDATEITEM, shellcon.SHCNF_PATHW, str(desktop), None)
