"""Diálogos de atualização no padrão da Ficha Tempo VLF."""
from tkinter import messagebox

import customtkinter as ctk

from atualizador import INTERVALO_MS, ServicoAtualizacao, mensagem_amigavel
from cores import COR_PRIMARIA, COR_PRIMARIA_HOVER, COR_TEXTO_SUAVE
from trabalho_ui import executar_em_segundo_plano


class ControladorAtualizacao:
    def __init__(self, janela, versao, servico=None):
        self.janela = janela
        self.versao = versao
        self.servico = servico or ServicoAtualizacao()
        self.thread = None
        self.dialogo = None
        self.timer = janela.after(2500, self._periodico)

    def _periodico(self):
        self.timer = self.janela.after(INTERVALO_MS, self._periodico)
        self.verificar()

    def parar(self):
        self.janela.after_cancel(self.timer)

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

        self.executar(lambda _: self.servico.verificar(manual), pronto)

    def mostrar(self):
        self.dialogo = dialogo = ctk.CTkToplevel(self.janela)
        dialogo.title('Atualização disponível')
        dialogo.geometry('580x390')
        dialogo.minsize(520, 340)
        dialogo.transient(self.janela)
        dialogo.protocol('WM_DELETE_WINDOW', self.adiar)
        ctk.CTkLabel(
            dialogo, text=f'Nova versão {self.nova.versao}',
            font=ctk.CTkFont(size=20, weight='bold'), text_color=COR_PRIMARIA,
        ).pack(anchor='w', padx=20, pady=(14, 0))
        ctk.CTkLabel(
            dialogo, text=f'Versão instalada {self.versao}', text_color=COR_TEXTO_SUAVE,
        ).pack(anchor='w', padx=20)
        notas = ctk.CTkTextbox(dialogo, wrap='word')
        notas.pack(fill='both', expand=True, padx=20, pady=(8, 0))
        notas.insert('1.0', self.nova.notas)
        notas.configure(state='disabled')
        self.status = ctk.CTkLabel(dialogo, text='Você decide quando atualizar.')
        self.status.pack(anchor='w', padx=20, pady=(6, 0))
        self.barra = ctk.CTkProgressBar(dialogo, progress_color=COR_PRIMARIA)
        self.barra.pack(fill='x', padx=20)
        self.barra.set(0)
        linha = ctk.CTkFrame(dialogo, fg_color='transparent')
        linha.pack(fill='x', padx=20, pady=12)
        self.acao = ctk.CTkButton(
            linha, text='Atualizar', fg_color=COR_PRIMARIA, hover_color=COR_PRIMARIA_HOVER,
            command=self.baixar, width=154,
        )
        self.acao.pack(side='right')
        self.depois = ctk.CTkButton(linha, text='Depois', command=self.adiar, width=82)
        self.depois.pack(side='right', padx=8)
        self.ignorar = ctk.CTkButton(linha, text='Ignorar esta versão', command=self._ignorar)
        self.ignorar.pack(side='left')
        if self.nova.baixada:
            self.pronta()
        dialogo.lift()

    def adiar(self):
        if self.thread:
            self.dialogo.withdraw()
        else:
            self.dialogo.destroy()
            self.dialogo = None

    def _ignorar(self):
        try:
            self.servico.ignorar(self.nova.versao)
        except OSError:
            messagebox.showerror('Atualizações', 'Não foi possível salvar a preferência.', parent=self.dialogo)
        else:
            self.adiar()

    def baixar(self):
        if self.thread:
            return
        self.acao.configure(state='disabled')
        self.ignorar.configure(state='disabled')
        self.status.configure(text='Baixando atualização. Você pode continuar trabalhando.')

        def pronto(_, erro):
            self.ignorar.configure(state='normal')
            if erro:
                self.dialogo.deiconify()
                self.status.configure(text='Não foi possível baixar a atualização. Tente novamente.')
                self.acao.configure(state='normal', text='Tentar novamente')
            else:
                self.pronta()

        self.executar(lambda progresso: self.servico.baixar(self.nova, progresso), pronto,
                      lambda valor: self.barra.set(max(0, min(100, valor)) / 100))

    def pronta(self):
        self.dialogo.deiconify()
        self.barra.set(1)
        self.status.configure(text='Download concluído. Você pode instalar e reiniciar.')
        self.acao.configure(state='normal', text='Instalar e reiniciar', command=self.instalar)

    def instalar(self):
        if self.thread:
            return
        if self.janela.ocupado:
            messagebox.showinfo('Operação em andamento', 'Aguarde a operação na Agenda.', parent=self.dialogo)
            return
        if not messagebox.askyesno(
            'Instalar atualização',
            'A Agenda será reiniciada. A seleção atual da planilha será descartada. Continuar?',
            parent=self.dialogo,
        ):
            return
        self.janela.bloquear_controles(True)
        for botao in (self.acao, self.depois, self.ignorar):
            botao.configure(state='disabled')
        self.dialogo.protocol('WM_DELETE_WINDOW', lambda: None)
        self.status.configure(text='Preparando a instalação…')

        def pronto(_, erro):
            if erro:
                self.janela.bloquear_controles(False)
                for botao in (self.acao, self.depois, self.ignorar):
                    botao.configure(state='normal')
                self.dialogo.protocol('WM_DELETE_WINDOW', self.adiar)
                self.status.configure(text='Não foi possível preparar a instalação.')
                messagebox.showerror('Atualizações', 'Não foi possível preparar a instalação.', parent=self.dialogo)
            else:
                self.janela.fechar()

        self.executar(lambda _: self.servico.preparar_instalacao(self.nova), pronto)
