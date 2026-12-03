import json
import shutil
import unittest
from datetime import date, datetime, time
from pathlib import Path
from tkinter import StringVar, Tcl
from types import SimpleNamespace
from unittest.mock import Mock, call, patch
from uuid import uuid4

from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError
from openpyxl import Workbook

from app_scheduler import COLUNAS, ErroPlanilha, exportar, ler_planilha
from google_calendar import ErroCredencial, caminho_chave, criar_servico
from gui import MARCADO, VAZIO, Janela, carregar_preferencias


def erro_calendar(codigo, reason):
    resposta = SimpleNamespace(status=codigo, reason="Google Calendar")
    corpo = json.dumps({"error": {"message": "fictício", "errors": [{"reason": reason}]}}).encode()
    return HttpError(resposta, corpo)


class AgendaTest(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(__file__).resolve().parent / "build" / "test-temp" / uuid4().hex
        self.pasta.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.pasta)

    def planilha(self, linhas, cabecalhos=COLUNAS):
        arquivo = self.pasta / "audiencias.xlsx"
        livro = Workbook()
        livro.active.append(cabecalhos)
        for linha in linhas:
            livro.active.append(linha)
        livro.save(arquivo)
        livro.close()
        return arquivo

    def test_validacao_preview_e_leitura_unica(self):
        arquivo = self.planilha([
            ("Ana Alves", date(2026, 11, 27), time(14, 30), "Audiência de instrução", "<Parte A>", "Parte B", "100-01"),
            ("Ana Melo", "28/11/2026", "9:15", "Inicial", "Parte C", "Parte D", "100-02"),
            ("Ana Alves", "27/11/2026", "24:00", "Inicial", "Parte A", "Parte B", "100-03"),
            ("Correspondente", date(2026, 11, 30), time(8), "Inicial", "Parte E", "Parte F", "100-04"),
        ])
        audiencias, problemas = ler_planilha(arquivo)
        self.assertEqual([item.advogado for item in audiencias], ["Ana Alves", "Ana Melo"])
        self.assertEqual(audiencias[1].inicio, datetime(2026, 11, 28, 9, 15))
        self.assertEqual([item.linha for item in problemas], [4])
        arquivo.unlink()
        service = Mock()
        resultado = exportar(service, "agenda-de-teste", ((audiencias[0], True),), Mock())
        corpo = service.events.return_value.insert.call_args.kwargs["body"]
        self.assertEqual(resultado.criados, 1)
        self.assertEqual(corpo["end"]["dateTime"], "2026-11-27T15:30:00")
        self.assertEqual(corpo["start"]["timeZone"], "America/Sao_Paulo")
        self.assertIn("&lt;Parte A&gt;", corpo["description"])
        self.assertEqual(corpo["summary"], "PRESENCIAL AUDIÊNCIA DE INSTRUÇÃO - Parte B x <Parte A> - 100-01")
        self.assertEqual(audiencias[0].evento(False)["summary"], "AUDIÊNCIA DE INSTRUÇÃO - Parte B x <Parte A> - 100-01")
        self.assertEqual([r["minutes"] for r in corpo["reminders"]["overrides"]], [30, 120])

    def test_lote_vazio_sem_chamadas(self):
        service = Mock()
        with self.assertRaises(ValueError):
            exportar(service, "agenda-de-teste", (), Mock())
        service.events.assert_not_called()

    def test_reenvio_do_mesmo_lote_e_falha_parcial(self):
        arquivo = self.planilha([
            ("Ana Alves", "2026-11-27", "13:00", "Inicial", "A", "B", "101"),
            ("Ana Alves", "2026-11-27", "16:00", "Inicial", "C", "D", "102"),
        ])
        audiencias, _ = ler_planilha(arquivo)
        lote = tuple((item, False) for item in audiencias)
        service = Mock()
        execucao = service.events.return_value.insert.return_value.execute
        execucao.side_effect = [{}, erro_calendar(403, "forbidden"), {}, {}]
        progresso = Mock()
        primeiro = exportar(service, "agenda-de-teste", lote, progresso)
        segundo = exportar(service, "agenda-de-teste", lote, progresso)
        for chamada in service.events.return_value.insert.call_args_list:
            self.assertNotIn("id", chamada.kwargs["body"])
        self.assertEqual((primeiro.criados, len(primeiro.falhas)), (1, 1))
        self.assertIn("permissão", primeiro.falhas[0][1])
        self.assertEqual((segundo.criados, len(segundo.falhas)), (2, 0))
        self.assertEqual(progresso.call_count, 4)

    def test_planilha_sem_colunas_exigidas(self):
        arquivo = self.planilha([], COLUNAS[:-1])
        with self.assertRaisesRegex(ErroPlanilha, "Num.Prc1"):
            ler_planilha(arquivo)

    def test_credencial_invalida_tem_mensagem_segura(self):
        arquivo = self.pasta / "configuracao-teste.json"
        with self.assertRaises(ErroCredencial):
            criar_servico(arquivo)
        for dados in ({"installed": {}}, {"type": "service_account"}):
            arquivo.write_text(json.dumps(dados), encoding="utf-8")
            with self.assertRaisesRegex(ErroCredencial, "conta de serviço"):
                criar_servico(arquivo)

    def test_conta_de_servico_pede_acesso_a_eventos(self):
        arquivo = self.pasta / "conta-teste.json"
        arquivo.write_text(json.dumps({"type": "service_account", "token_uri": "https://example.invalid",
                                      "client_email": "conta@example.test"}), encoding="utf-8")
        with patch("google_calendar.EMAIL_CONTA_SERVICO", "conta@example.test"), patch(
            "google_calendar.Credentials.from_service_account_info"
        ) as credenciais:
            with criar_servico(arquivo) as servico:
                self.assertIsNotNone(servico.events())
        self.assertEqual(credenciais.call_args.args[0]["token_uri"], "https://oauth2.googleapis.com/token")
        self.assertEqual(credenciais.call_args.kwargs["scopes"], ["https://www.googleapis.com/auth/calendar.events"])

    def test_versao_instalada_reconhece_chave_local_da_conta(self):
        instalada = self.pasta / "app" / "google-service-account.json"
        instalada.parent.mkdir()
        anterior = self.pasta / "chave-configurada.json"
        exe = instalada.parent / "current" / "AgendaAudiencias.exe"
        with patch("google_calendar.pasta_dados", return_value=self.pasta), patch(
            "google_calendar.sys.frozen", True, create=True
        ), patch("google_calendar.sys.executable", str(exe)), patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(caminho_chave(None))
            anterior.touch()
            self.assertEqual(caminho_chave(str(anterior)), anterior)
            instalada.touch()
            self.assertEqual(caminho_chave(str(anterior)), instalada)

    def test_recupera_agenda_legada_e_preserva_campo_unico(self):
        atual = self.pasta / "preferencias.json"
        anterior = self.pasta / "config.json"
        atual.write_text('{"calendarios_por_advogado":{"bia":"bia@example.test"}}', encoding="utf-8")
        self.assertEqual(carregar_preferencias(atual, anterior)["calendario_id"], "")
        anterior.write_text('{"calendar_id":"agenda@example.test"}', encoding="utf-8")
        self.assertEqual(carregar_preferencias(atual, anterior)["calendario_id"], "agenda@example.test")
        atual.write_text('{"calendario_id":""}', encoding="utf-8")
        self.assertEqual(carregar_preferencias(atual, anterior)["calendario_id"], "")

    def test_mesma_agenda_ao_trocar_de_advogado_e_envio_para_id_manualmente_digitado(self):
        tcl = Tcl()
        item = SimpleNamespace(linha=2, evento=Mock(return_value={}))
        janela = SimpleNamespace(
            advogado=StringVar(tcl), agenda=StringVar(tcl, value="agenda-antiga@example.test"),
            prefs={"calendario_id": "agenda-antiga@example.test"},
            ocupado=False, bloqueado=False, _lote=lambda: ((item, False),),
            _preencher_tabela=Mock(), _salvar_preferencias=Mock(), _status=Mock(),
            _trabalho=lambda tarefa, fim, *_args, **_kwargs: fim(tarefa(Mock()), None),
        )
        janela._exportacao_pronta = lambda *args: Janela._exportacao_pronta(janela, *args)
        with patch("gui.criar_servico") as criar, patch("gui.caminho_chave", return_value="chave"):
            Janela._mostrar_advogado(janela, "ANA")
            self.assertEqual(janela.agenda.get(), "agenda-antiga@example.test")
            janela.agenda.set("bia@example.test")
            Janela._mostrar_advogado(janela, "Bia")
            Janela._exportar(janela)
            janela.agenda.set("primary")
            Janela._exportar(janela)
        self.assertEqual(criar.call_args_list, [call("chave")])
        inserir = criar.return_value.__enter__.return_value.events.return_value.insert
        inserir.assert_called_once_with(calendarId="bia@example.test", body={})
        self.assertEqual(janela.prefs["calendario_id"], "bia@example.test")

    def test_primeiro_nome_exclusao_e_sinalizacao_presencial(self):
        arquivo = self.planilha([
            ("Ana Alves", "2026-11-27", "13:00", "Inicial", "A", "B", "101"),
            ("Ana Melo", "2026-11-27", "16:00", "Inicial", "C", "D", "102"),
            ("Bia Cruz", "2026-11-28", "9:00", "Inicial", "C", "D", "103"),
        ])
        tcl = Tcl()
        janela = SimpleNamespace(prefs={}, advogado=StringVar(tcl), registros={}, tabela=Mock(),
                                 combo_advogado=Mock(), _atualizar_contagem=Mock(),
                                 _sincronizar_controles=Mock(), _status=Mock())
        janela.tabela.get_children.return_value = ()
        janela._mostrar_advogado = lambda nome: Janela._mostrar_advogado(janela, nome)
        janela._preencher_tabela = lambda: Janela._preencher_tabela(janela)
        Janela._planilha_pronta(janela, ler_planilha(arquivo), None)
        janela.combo_advogado.configure.assert_called_once_with(values=["Ana", "Bia"])
        self.assertEqual(janela.advogado.get(), "Ana")
        self.assertEqual(list(janela.registros), ["2", "3"])
        janela.tabela.set.side_effect = lambda item, coluna: MARCADO if (item, coluna) in {
            ("2", "excluir"), ("3", "presencial"),
        } else VAZIO
        Janela._excluir_selecionados(janela)
        janela.tabela.delete.assert_called_with("2")
        self.assertEqual(Janela._lote(janela), ((janela.audiencias[1], True),))

    def test_falha_de_credencial_interrompe_lote(self):
        arquivo = self.planilha([
            ("Ana Alves", "2026-11-27", "13:00", "Inicial", "A", "B", "101"),
            ("Ana Alves", "2026-11-27", "16:00", "Inicial", "C", "D", "102"),
        ])
        audiencias, _ = ler_planilha(arquivo)
        service = Mock()
        inserir = service.events.return_value.insert
        inserir.return_value.execute.side_effect = RefreshError("erro fictício")
        resultado = exportar(service, "agenda-de-teste", tuple((item, False) for item in audiencias), Mock())
        self.assertEqual(inserir.call_count, 1)
        self.assertEqual([linha for linha, _ in resultado.falhas], [2, 3])
        self.assertTrue(all("suporte do VLF" in motivo for _, motivo in resultado.falhas))
