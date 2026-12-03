import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import atualizador
from atualizacao_ui import ControladorAtualizacao


class GerenciadorFalso:
    def __init__(self):
        self.alvo = SimpleNamespace(Version="1.1.0", NotesMarkdown="Correções", PackageId=atualizador.APP_ID)
        self.info = SimpleNamespace(TargetFullRelease=self.alvo, IsDowngrade=False)
        self.pendente = None
        self.downloads = 0
        self.aplicacoes = []
        self.falhar = False

    def get_current_version(self):
        return "1.0.0"

    def get_update_pending_restart(self):
        return self.pendente

    def check_for_updates(self):
        if self.falhar:
            raise OSError("sem rede")
        return self.info

    def download_updates(self, info, progress_callback=None):
        self.downloads += 1
        if self.falhar:
            raise OSError("interrompido")
        self.pendente = info.TargetFullRelease
        if progress_callback:
            progress_callback(100)

    def wait_exit_then_apply_updates(self, update, **kwargs):
        self.aplicacoes.append((update, kwargs))


class AtualizadorTest(unittest.TestCase):
    def setUp(self):
        self.mgr = GerenciadorFalso()
        self.servico = atualizador.ServicoAtualizacao(lambda: self.mgr)

    def test_consultar_nao_baixa_nem_instala(self):
        nova = self.servico.verificar()
        self.assertEqual(nova.versao, "1.1.0")
        self.assertEqual(self.mgr.downloads, 0)
        self.assertFalse(self.mgr.aplicacoes)

    def test_preparar_instalacao_usa_modo_silencioso_e_reinicia(self):
        nova = self.servico.verificar()
        self.servico.baixar(nova)
        self.assertEqual(self.mgr.downloads, 1)
        self.assertFalse(self.mgr.aplicacoes)
        self.servico.preparar_instalacao(nova)
        self.assertEqual(self.mgr.aplicacoes, [(nova.pacote, {"silent": True, "restart": True})])

    def test_consulta_reaproveita_pacote_pendente_sem_rede(self):
        self.mgr.pendente = self.mgr.alvo
        self.mgr.falhar = True
        nova = self.servico.verificar()
        self.assertTrue(nova.baixada)
        self.assertFalse(self.mgr.aplicacoes)

    def test_download_interrompido_nao_permite_instalar(self):
        nova = self.servico.verificar()
        self.mgr.falhar = True
        with self.assertRaises(OSError):
            self.servico.baixar(nova)
        with self.assertRaises(RuntimeError):
            self.servico.preparar_instalacao(nova)
        self.assertFalse(self.mgr.aplicacoes)

    def test_recusa_downgrade_e_pre_release(self):
        for versao in ["1.0.0", "0.9.0", "1.2.0-beta.1"]:
            self.mgr.alvo.Version = versao
            self.assertIsNone(self.servico.verificar())

    def test_mensagem_so_culpa_conexao_quando_servidor_nao_respondeu(self):
        self.assertNotIn("Confira sua conexão",
                         atualizador.mensagem_amigavel(RuntimeError("Network error: Http error: http status: 404")))
        self.assertIn("Confira sua conexão",
                      atualizador.mensagem_amigavel(RuntimeError("Network error: Http error: io: host desconhecido")))
        self.assertEqual(atualizador.mensagem_amigavel(atualizador.NaoInstalado("instale pelo instalador")),
                         "instale pelo instalador")


class ControladorAtualizacaoTest(unittest.TestCase):
    def setUp(self):
        self.mgr = GerenciadorFalso()
        self.janela = Mock(ocupado=False)
        servico = atualizador.ServicoAtualizacao(lambda: self.mgr)
        self.controlador = ControladorAtualizacao(self.janela, "1.0.0", servico)
        self.controlador.executar = self.executar_imediatamente

    @staticmethod
    def executar_imediatamente(funcao, callback, progresso=lambda *_: None):
        try:
            resultado = funcao(progresso)
        except Exception as erro:
            callback(None, erro)
        else:
            callback(resultado, None)

    @patch("atualizacao_ui.messagebox")
    @patch("atualizacao_ui.ctk")
    def test_atualiza_e_reinicia_automaticamente(self, ctk, messagebox):
        self.controlador._periodico()

        self.assertEqual(self.mgr.downloads, 1)
        self.assertEqual(len(self.mgr.aplicacoes), 1)
        self.janela.fechar.assert_called_once_with()
        self.assertFalse(messagebox.mock_calls)
        ctk.CTkButton.return_value.pack.assert_not_called()

    @patch("atualizacao_ui.ctk")
    def test_pacote_ja_baixado_aguarda_operacao_antes_de_reiniciar(self, _ctk):
        self.janela.ocupado = True
        self.mgr.pendente = self.mgr.alvo
        self.controlador.verificar()

        self.assertFalse(self.mgr.aplicacoes)
        self.janela.fechar.assert_not_called()
        self.janela.ocupado = False
        retomar = self.janela.after.call_args.args[1]
        retomar()

        self.assertEqual(self.mgr.downloads, 0)
        self.assertEqual(len(self.mgr.aplicacoes), 1)
        self.janela.fechar.assert_called_once_with()

    @patch("atualizacao_ui.ctk")
    def test_repete_automaticamente_download_que_falhou(self, _ctk):
        with patch.object(self.mgr, "download_updates", side_effect=OSError("sem rede")):
            self.controlador._periodico()

        self.assertFalse(self.mgr.aplicacoes)
        self.janela.fechar.assert_not_called()

        self.controlador._periodico()

        self.assertEqual(self.mgr.downloads, 1)
        self.assertEqual(len(self.mgr.aplicacoes), 1)
        self.janela.fechar.assert_called_once_with()
