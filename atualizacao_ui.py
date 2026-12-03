"""Diálogos de atualização no padrão da Ficha Tempo VLF."""
from tkinter import messagebox

import customtkinter as ctk

from atualizador import INTERVALO_MS, ServicoAtualizacao, mensagem_amigavel
from cores import (
    COR_AZUL, COR_FUNDO, COR_FUNDO_CARD,
    COR_PRIMARIA, COR_PRIMARIA_HOVER, COR_TEXTO_SUAVE,
)
from trabalho_ui import executar_em_segundo_plano


class ControladorAtualizacao:
    def __init__(self, janela, versao, servico=None):
        self.janela = janela
        self.versao = versao
        self.servico = servico or ServicoAtualizacao()
        self.thread = None
        self.dialogo = None
        self.tentar_novamente = None
        self.timer_instalacao = None
        self.timer = janela.after(2500, self._periodico)

    def _periodico(self):
        self.timer = self.janela.after(INTERVALO_MS, self._periodico)
        if self.tentar_novamente is not None:
            self.tentar_novamente()
        else:
            self.verificar()

    def parar(self):
        self.janela.after_cancel(self.timer)
        if self.timer_instalacao is not None:
            self.janela.after_cancel(self.timer_instalacao)

    def executar(self, funcao, callback, progresso=lambda *_: None):
        def finalizar(resultado, erro):
            self.thread = None
            callback(resultado, erro)

        self.thread = executar_em_segundo_plano(self.janela, funcao, finalizar, progresso)

    def verificar(self, manual=False):
        if self.thread:
            if manual:
                messagebox.showinfo('Atualizações', 'Já existe uma operação em andamento.', parent=self.janela)
            return
        if self.dialogo is not None:
            if manual:
                self.dialogo.deiconify()
                self.dialogo.lift()
            return

        def pronto(nova, erro):
            if erro:
                if manual:
                    messagebox.showwarning('Atualizações', mensagem_amigavel(erro), parent=self.janela)
            elif nova:
                self.nova = nova
                self.mostrar()
            elif manual:
                mensagem = f'Você está usando a versão mais recente disponível ({self.versao}).'
                messagebox.showinfo('Atualizações', mensagem, parent=self.janela)

        self.executar(lambda _: self.servico.verificar(), pronto)

    def mostrar(self):
        self.dialogo = dialogo = ctk.CTkToplevel(self.janela, fg_color=COR_FUNDO)
        dialogo.title('Atualização automática')
        dialogo.geometry('580x390')
        dialogo.minsize(520, 340)
        dialogo.transient(self.janela)
        dialogo.protocol('WM_DELETE_WINDOW', dialogo.withdraw)
        ctk.CTkLabel(
            dialogo, text=f'Nova versão {self.nova.versao}',
            font=ctk.CTkFont(size=20, weight='bold'), text_color=COR_PRIMARIA,
        ).pack(anchor='w', padx=20, pady=(14, 0))
        ctk.CTkLabel(
            dialogo, text=f'Versão instalada {self.versao}', text_color=COR_TEXTO_SUAVE,
        ).pack(anchor='w', padx=20)
        notas = ctk.CTkTextbox(dialogo, wrap='word', fg_color=COR_FUNDO_CARD)
        notas.pack(fill='both', expand=True, padx=20, pady=(8, 0))
        notas.insert('1.0', self.nova.notas)
        notas.configure(state='disabled')
        self.status = ctk.CTkLabel(dialogo, text='')
        self.status.pack(anchor='w', padx=20, pady=(6, 0))
        self.barra = ctk.CTkProgressBar(dialogo, progress_color=COR_AZUL)
        self.barra.pack(fill='x', padx=20, pady=(0, 12))
        self.barra.set(0)
        self.acao = ctk.CTkButton(
            dialogo, text='Tentar novamente', fg_color=COR_PRIMARIA,
            hover_color=COR_PRIMARIA_HOVER, width=154,
        )
        dialogo.lift()
        if self.nova.baixada:
            self.instalar()
        else:
            self.baixar()

    def mostrar_falha(self, mensagem, tentar_novamente):
        self.tentar_novamente = tentar_novamente
        self.dialogo.deiconify()
        self.status.configure(text=mensagem)
        self.acao.configure(command=tentar_novamente)
        self.acao.pack(anchor='e', padx=20, pady=(0, 12))

    def baixar(self):
        if self.thread:
            return
        self.tentar_novamente = None
        self.acao.pack_forget()
        self.barra.set(0)
        self.status.configure(text='Baixando atualização. A Agenda será reiniciada ao concluir.')

        def pronto(_, erro):
            if erro:
                self.mostrar_falha('Não foi possível baixar a atualização.', self.baixar)
            else:
                self.instalar()

        self.executar(lambda progresso: self.servico.baixar(self.nova, progresso), pronto,
                      lambda valor: self.barra.set(max(0, min(100, valor)) / 100))

    def instalar(self):
        self.timer_instalacao = None
        if self.thread:
            return
        self.tentar_novamente = None
        self.acao.pack_forget()
        self.barra.set(1)
        if self.janela.ocupado:
            self.status.configure(text='A Agenda será reiniciada após a operação em andamento.')
            self.timer_instalacao = self.janela.after(1000, self.instalar)
            return
        self.janela.bloquear_controles(True)
        self.status.configure(text='Instalando atualização e reiniciando a Agenda…')

        def pronto(_, erro):
            if erro:
                self.janela.bloquear_controles(False)
                self.mostrar_falha('Não foi possível instalar a atualização.', self.instalar)
            else:
                self.janela.fechar()

        self.executar(lambda _: self.servico.preparar_instalacao(self.nova), pronto)
