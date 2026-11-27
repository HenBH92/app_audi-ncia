"""Interface Windows da Agenda de Audiências VLF."""

from pathlib import Path
from tkinter import StringVar, filedialog, messagebox, ttk
from tkinter.font import Font

import customtkinter as ctk
from PIL import Image

from app_info import APP_NOME, APP_VERSAO, pasta_dados, recurso
from app_scheduler import ErroPlanilha, exportar, ler_planilha, normalizar
from atualizacao_ui import ControladorAtualizacao
from cores import (
    COR_BORDA_CARD, COR_FUNDO_CARD, COR_HEADER_BORDA, COR_HEADER_FUNDO,
    COR_HOVER_NEUTRO, COR_PERIGO, COR_PRIMARIA, COR_PRIMARIA_CLARA,
    COR_PRIMARIA_HOVER, COR_TEXTO_SUAVE,
)
from google_calendar import ErroCredencial, caminho_chave, criar_servico
from persistencia import gravar_json_atomico, ler_preferencias
from trabalho_ui import executar_em_segundo_plano


MARCADO, VAZIO = "☑", "☐"
SEM_ADVOGADO = "Selecione o advogado"


class Janela(ctk.CTk):
    def __init__(self, *, atualizacoes=True, configuracao=None):
        ctk.set_appearance_mode("light")
        super().__init__(fg_color="white")
        self.title(f"{APP_NOME} v{APP_VERSAO}")
        self.iconbitmap(str(recurso("vlf_icon.ico")))
        self.geometry("1160x720")
        self.minsize(940, 620)
        self.protocol("WM_DELETE_WINDOW", self._pedir_fechamento)
        self.estilo = ttk.Style(self)
        self.ocupado = False
        self.exportando = False
        self.bloqueado = False
        self.configuracao = configuracao if configuracao is not None else pasta_dados() / "preferencias.json"
        self.prefs = ler_preferencias(self.configuracao)
        self.credencial = caminho_chave(self.prefs.get("credencial_google"))
        agendas = self.prefs.get("calendarios_por_advogado")
        self.agendas = agendas if isinstance(agendas, dict) else {}
        self.audiencias, self.problemas = (), ()
        self.registros = {}
        self.planilha = StringVar(self)
        self.advogado = StringVar(self, value=SEM_ADVOGADO)
        self.agenda = StringVar(self)
        self.status = StringVar(self, value="Selecione uma planilha para começar.")
        self.nome_credencial = StringVar(self, value=Path(self.credencial).name or "Selecione a chave JSON")
        self._construir()
        self.atualizador = ControladorAtualizacao(self, APP_VERSAO) if atualizacoes else None
        self.agenda.trace_add("write", lambda *_: self._sincronizar_controles())
        self._sincronizar_controles()

    def _botao(self, pai, texto, acao, *, principal=False, largura=0):
        return ctk.CTkButton(
            pai, text=texto, command=acao, width=largura, height=34,
            fg_color=COR_PRIMARIA if principal else "transparent",
            hover_color=COR_PRIMARIA_HOVER if principal else COR_HOVER_NEUTRO,
            text_color="white" if principal else COR_PRIMARIA,
            border_width=0 if principal else 1, border_color=COR_BORDA_CARD,
        )

    def _rotulo(self, pai, texto, *, titulo=False):
        return ctk.CTkLabel(
            pai, text=texto, text_color=COR_PRIMARIA,
            font=ctk.CTkFont(size=15 if titulo else 13, weight="bold" if titulo else "normal"),
        )

    def _quadro(self, pai):
        return ctk.CTkFrame(pai, fg_color=COR_FUNDO_CARD, border_width=1, border_color=COR_BORDA_CARD)

    def _construir(self):
        topo = ctk.CTkFrame(self, fg_color=COR_HEADER_FUNDO, corner_radius=0)
        topo.pack(fill="x")
        linha = ctk.CTkFrame(topo, fg_color="transparent")
        linha.pack(fill="x", padx=24, pady=10)
        with Image.open(recurso("logo_VLF.png"), formats=("PNG",)) as imagem:
            logo = ctk.CTkImage(imagem.copy(), size=(145, round(145 * imagem.height / imagem.width)))
        placa = ctk.CTkFrame(linha, fg_color="white", corner_radius=8)
        placa.pack(side="left")
        ctk.CTkLabel(placa, text="", image=logo).pack(padx=10, pady=5)
        ctk.CTkLabel(
            linha, text=APP_NOME, text_color=COR_PRIMARIA, font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(side="left", padx=24)
        ctk.CTkFrame(topo, fg_color=COR_HEADER_BORDA, height=1).pack(fill="x")

        rodape = ctk.CTkFrame(self, fg_color=COR_HEADER_FUNDO, corner_radius=0)
        rodape.pack(fill="x", side="bottom")
        self.btn_atualizar = ctk.CTkButton(
            rodape, text=f"v{APP_VERSAO} · Verificar atualizações", width=0, height=24,
            fg_color="transparent", text_color=COR_TEXTO_SUAVE, hover_color=COR_HOVER_NEUTRO,
            command=lambda: self.atualizador and self.atualizador.verificar(manual=True),
        )
        self.btn_atualizar.pack(side="left", padx=16, pady=3)
        ctk.CTkLabel(rodape, text="VLF Advogados", text_color=COR_TEXTO_SUAVE).pack(side="right", padx=16)

        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=16, pady=12)
        self._construir_campos(corpo)

        acoes = ctk.CTkFrame(corpo, fg_color="transparent")
        acoes.pack(fill="x", side="bottom", pady=(10, 0))
        self.btn_exportar = self._botao(acoes, "Exportar para o Google Calendar", self._exportar, principal=True)
        self.btn_exportar.pack(side="right")
        self.progresso = ctk.CTkProgressBar(acoes, width=116, progress_color=COR_PRIMARIA)
        self.progresso.pack(side="right", padx=12)
        self.progresso.set(0)
        self.indicador = ctk.CTkLabel(
            acoes, textvariable=self.status, text_color=COR_TEXTO_SUAVE, anchor="w", justify="left", wraplength=550,
        )
        self.indicador.pack(side="left", fill="x", expand=True)
        self._construir_tabela(corpo)

    def _construir_campos(self, pai):
        quadro = self._quadro(pai)
        quadro.pack(fill="x", pady=(0, 10))
        quadro.grid_columnconfigure(1, weight=1)
        self._rotulo(quadro, "Planilha").grid(row=0, column=0, sticky="w", padx=12, pady=(10, 6))
        ctk.CTkEntry(
            quadro, textvariable=self.planilha, state="readonly", border_color=COR_BORDA_CARD, fg_color="white",
        ).grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=(10, 6))
        self.btn_planilha = self._botao(quadro, "Selecionar .xlsx", self._selecionar_planilha)
        self.btn_planilha.grid(row=0, column=2, sticky="ew", padx=(0, 12), pady=(10, 6))
        self._rotulo(quadro, "Advogado").grid(row=1, column=0, sticky="w", padx=12, pady=(0, 6))
        self.combo_advogado = ctk.CTkComboBox(
            quadro, variable=self.advogado, values=[], command=self._escolher_advogado, state="readonly",
            border_color=COR_BORDA_CARD, button_color=COR_PRIMARIA, button_hover_color=COR_PRIMARIA_HOVER,
        )
        self.combo_advogado.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(0, 12), pady=(0, 6))
        self._rotulo(quadro, "ID da agenda").grid(row=2, column=0, sticky="w", padx=12, pady=(0, 6))
        self.campo_agenda = ctk.CTkEntry(
            quadro, textvariable=self.agenda, border_color=COR_BORDA_CARD, fg_color="white",
        )
        self.campo_agenda.grid(row=2, column=1, sticky="ew", padx=(0, 8), pady=(0, 6))
        self.btn_ajuda = self._botao(quadro, "Como configurar", self._ajuda_calendario)
        self.btn_ajuda.grid(row=2, column=2, sticky="ew", padx=(0, 12), pady=(0, 6))
        self._rotulo(quadro, "Conta de serviço").grid(row=3, column=0, sticky="w", padx=12, pady=(0, 8))
        ctk.CTkLabel(
            quadro, textvariable=self.nome_credencial, text_color=COR_TEXTO_SUAVE, anchor="w", wraplength=540,
        ).grid(row=3, column=1, sticky="ew", padx=(0, 8), pady=(0, 8))
        self.btn_credencial = self._botao(quadro, "Configurar chave JSON", self._selecionar_credencial)
        self.btn_credencial.grid(row=3, column=2, sticky="ew", padx=(0, 12), pady=(0, 8))

    def _construir_tabela(self, pai):
        quadro = self._quadro(pai)
        quadro.pack(fill="both", expand=True)
        barra = ctk.CTkFrame(quadro, fg_color="transparent")
        barra.pack(fill="x", padx=12, pady=(8, 5))
        self._rotulo(barra, "Audiências", titulo=True).pack(side="left")
        self.contagem = ctk.CTkLabel(barra, text="0 selecionadas", text_color=COR_TEXTO_SUAVE)
        self.contagem.pack(side="left", padx=10)
        self.btn_marcar = self._botao(barra, "Marcar todas", lambda: self._marcar_todas(True))
        self.btn_marcar.pack(side="right")
        self.btn_desmarcar = self._botao(barra, "Desmarcar todas", lambda: self._marcar_todas(False))
        self.btn_desmarcar.pack(side="right", padx=8)

        tabela = ctk.CTkFrame(quadro, fg_color="transparent")
        tabela.pack(fill="both", expand=True, padx=12, pady=(0, 5))
        tabela.grid_columnconfigure(0, weight=1)
        tabela.grid_rowconfigure(0, weight=1)
        colunas = (
            ("incluir", "Incluir", 62, False), ("data", "Data", 90, False), ("hora", "Hora", 65, False),
            ("movimento", "Movimentação", 163, True), ("cliente", "Cliente", 135, True),
            ("outra", "Outra parte", 135, True), ("processo", "Processo", 147, True),
            ("presencial", "Presencial", 82, False),
        )
        self.estilo.theme_use("clam")
        self.estilo.configure("Agenda.Treeview", rowheight=29, font=("Segoe UI", 10), borderwidth=0,
                              background="white", fieldbackground="white")
        self.estilo.configure("Agenda.Treeview.Heading", background=COR_PRIMARIA_CLARA,
                              foreground=COR_PRIMARIA, font=("Segoe UI", 10, "bold"), padding=(6, 5))
        self.estilo.map("Agenda.Treeview", background=[("selected", COR_PRIMARIA)],
                        foreground=[("selected", "white")])
        self.tabela = ttk.Treeview(tabela, style="Agenda.Treeview", show="headings",
                                   columns=[coluna[0] for coluna in colunas])
        for chave, nome, largura, expandir in colunas:
            self.tabela.heading(chave, text=nome)
            self.tabela.column(chave, width=largura, minwidth=largura if not expandir else 75,
                               stretch=expandir, anchor="w" if expandir else "center")
        self.tabela.tag_configure("alternada", background=COR_FUNDO_CARD)
        self.tabela.tag_configure("incorreta", foreground=COR_PERIGO)
        self.tabela.tag_configure("presencial", background="#e8f5e9")
        self.tabela.grid(row=0, column=0, sticky="nsew")
        vertical = ttk.Scrollbar(tabela, orient="vertical", command=self.tabela.yview)
        horizontal = ttk.Scrollbar(tabela, orient="horizontal", command=self.tabela.xview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.tabela.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tabela.bind("<Button-1>", self._clicar_tabela)
        self.tabela.bind("<Double-1>", self._ajustar_coluna)
        self.tabela.bind("<space>", lambda _: self._alternar(self.tabela.focus(), "incluir"))
        self.tabela.bind("<KeyPress-p>", lambda _: self._alternar(self.tabela.focus(), "presencial"))
        ctk.CTkLabel(
            quadro, text="Use Espaço para incluir ou excluir e P para marcar presença física.",
            text_color=COR_TEXTO_SUAVE, font=ctk.CTkFont(size=11),
        ).pack(anchor="w", padx=12, pady=(0, 5))

    def _salvar_preferencias(self):
        try:
            gravar_json_atomico(self.configuracao, self.prefs)
        except OSError:
            self._status("Não foi possível guardar as preferências neste computador.", erro=True)

    def _status(self, texto, *, erro=False):
        self.indicador.configure(text_color=COR_PERIGO if erro else COR_TEXTO_SUAVE)
        self.status.set(texto)

    def _sincronizar_controles(self):
        livre = not (self.ocupado or self.bloqueado)
        for botao in (self.btn_planilha, self.btn_ajuda, self.btn_credencial, self.btn_atualizar):
            botao.configure(state="normal" if livre else "disabled")
        self.combo_advogado.configure(state="readonly" if livre and self.combo_advogado.cget("values") else "disabled")
        self.campo_agenda.configure(state="normal" if livre and self.advogado.get() != SEM_ADVOGADO else "disabled")
        for botao in (self.btn_marcar, self.btn_desmarcar):
            botao.configure(state="normal" if livre and self.registros else "disabled")
        pode_exportar = livre and self.credencial and self.agenda.get().strip() and self._lote()
        self.btn_exportar.configure(state="normal" if pode_exportar else "disabled")

    def bloquear_controles(self, bloquear):
        self.bloqueado = bloquear
        self._sincronizar_controles()

    def _trabalho(self, tarefa, concluido, mensagem, *, progresso=False):
        if self.ocupado or self.bloqueado:
            return
        self.ocupado = True
        self.exportando = progresso
        self._sincronizar_controles()
        self._status(mensagem)
        if progresso:
            self.progresso.set(0)
        else:
            self.progresso.configure(mode="indeterminate")
            self.progresso.start()

        def fim(resultado, erro):
            self.ocupado = False
            self.exportando = False
            self.progresso.stop()
            self.progresso.configure(mode="determinate")
            if not progresso:
                self.progresso.set(0)
            try:
                concluido(resultado, erro)
            finally:
                self._sincronizar_controles()

        executar_em_segundo_plano(self, tarefa, fim, lambda pos, total: self.progresso.set(pos / total))

    def _selecionar_planilha(self):
        caminho = filedialog.askopenfilename(parent=self, filetypes=[("Planilha Excel", "*.xlsx")])
        if not caminho:
            return
        self.planilha.set(caminho)
        self.audiencias, self.problemas = (), ()
        self.combo_advogado.configure(values=[])
        self._mostrar_advogado(SEM_ADVOGADO)
        self._trabalho(lambda _: ler_planilha(caminho), self._planilha_pronta, "Lendo planilha…")

    def _planilha_pronta(self, resultado, erro):
        if erro:
            mensagem = str(erro) if isinstance(erro, ErroPlanilha) else "Não foi possível ler a planilha selecionada."
            self._status(mensagem, erro=True)
            return
        self.audiencias, self.problemas = resultado
        nomes = {}
        for item in (*self.audiencias, *self.problemas):
            nomes.setdefault(normalizar(item.advogado), item.advogado)
        opcoes = sorted(nomes.values(), key=normalizar)
        self.combo_advogado.configure(values=opcoes)
        salvo = nomes.get(normalizar(self.prefs.get("advogado")))
        self._mostrar_advogado(salvo or (opcoes[0] if len(opcoes) == 1 else SEM_ADVOGADO))
        self._status("Confira as audiências antes de exportar." if self.registros else
                     "Selecione o advogado." if opcoes else "Nenhuma audiência encontrada na primeira aba.")

    def _escolher_advogado(self, nome):
        self.prefs["advogado"] = nome
        self._mostrar_advogado(nome)
        self._status("Confira as audiências antes de exportar.")
        self._salvar_preferencias()
        self._sincronizar_controles()

    def _mostrar_advogado(self, nome):
        self.advogado.set(nome)
        self._preencher_tabela()
        destino = self.agendas.get(normalizar(nome))
        self.agenda.set(destino if isinstance(destino, str) else "")

    def _preencher_tabela(self):
        self.tabela.delete(*self.tabela.get_children())
        self.registros.clear()
        nome = normalizar(self.advogado.get())
        audiencias = {item.linha: item for item in self.audiencias if normalizar(item.advogado) == nome}
        problemas = {item.linha: item for item in self.problemas if normalizar(item.advogado) == nome}
        for indice, linha in enumerate(sorted(audiencias.keys() | problemas.keys())):
            chave = str(linha)
            if linha in problemas:
                valores = ("—", "", "", f"Linha {linha} · {problemas[linha].motivo}", "", "", "", "—")
                tags = ("incorreta",)
            else:
                item = audiencias[linha]
                self.registros[chave] = item
                hora = item.inicio.time().isoformat(timespec="seconds" if item.inicio.second else "minutes")
                valores = (MARCADO, item.inicio.strftime("%d/%m/%Y"), hora,
                           item.movimento, item.cliente, item.outra_parte, item.processo, VAZIO)
                tags = ("alternada",) if indice % 2 else ()
            self.tabela.insert("", "end", iid=chave, values=valores, tags=tags)
        self._atualizar_contagem()

    def _clicar_tabela(self, evento):
        if self.tabela.identify_region(evento.x, evento.y) == "cell":
            coluna = {"#1": "incluir", "#8": "presencial"}.get(self.tabela.identify_column(evento.x))
            if coluna:
                item = self.tabela.identify_row(evento.y)
                if item:
                    self.tabela.focus_set()
                    self.tabela.focus(item)
                    self.tabela.selection_set(item)
                return self._alternar(item, coluna)

    def _ajustar_coluna(self, evento):
        if self.tabela.identify_region(evento.x, evento.y) != "heading":
            return
        coluna = self.tabela.identify_column(evento.x)
        fonte = Font(root=self, font=self.estilo.lookup("Agenda.Treeview", "font"))
        negrito = Font(root=self, font=self.estilo.lookup("Agenda.Treeview.Heading", "font"))
        largura = negrito.measure(self.tabela.heading(coluna, "text"))
        for item in self.tabela.get_children():
            largura = max(largura, fonte.measure(self.tabela.set(item, coluna)))
        self.tabela.column(coluna, width=largura + 20)

    def _alternar(self, item, coluna):
        if item in self.registros and not (self.ocupado or self.bloqueado):
            novo = VAZIO if self.tabela.set(item, coluna) == MARCADO else MARCADO
            self.tabela.set(item, coluna, novo)
            if coluna == "presencial":
                tags = set(self.tabela.item(item, "tags"))
                if novo == MARCADO:
                    tags.add("presencial")
                else:
                    tags.discard("presencial")
                self.tabela.item(item, tags=sorted(tags))
            self._atualizar_contagem()
            self._sincronizar_controles()
        return "break"

    def _marcar_todas(self, incluir):
        for item in self.registros:
            self.tabela.set(item, "incluir", MARCADO if incluir else VAZIO)
        self._atualizar_contagem()
        self._sincronizar_controles()

    def _lote(self):
        return tuple((audiencia, self.tabela.set(item, "presencial") == MARCADO)
                     for item, audiencia in self.registros.items() if self.tabela.set(item, "incluir") == MARCADO)

    def _atualizar_contagem(self):
        pendentes = len(self.tabela.get_children()) - len(self.registros)
        aviso = f" · {pendentes} com pendência" if pendentes else ""
        self.contagem.configure(text=f"{len(self._lote())} de {len(self.registros)} selecionadas{aviso}")

    def _ajuda_calendario(self):
        messagebox.showinfo(
            "Configurar o Google Calendar",
            "1. No computador que faz os envios, configure uma vez a chave JSON da conta de serviço. "
            "A mesma conta será usada para a equipe.\n\n"
            "2. Cada colega deve compartilhar a agenda com o e-mail da conta de serviço e conceder a permissão "
            "Fazer alterações e ver detalhes do evento.\n\n"
            "3. Selecione o advogado e informe o ID exibido em Integrar agenda no Google Agenda. "
            "O aplicativo guarda o ID para esse advogado após o primeiro envio confirmado.",
            parent=self,
        )

    def _selecionar_credencial(self):
        caminho = filedialog.askopenfilename(parent=self, filetypes=[("Chave da conta de serviço", "*.json")])
        if caminho:
            self.credencial = caminho
            self.nome_credencial.set(Path(caminho).name)
            self.prefs["credencial_google"] = caminho
            self._salvar_preferencias()
            self._sincronizar_controles()

    def _exportar(self):
        lote = self._lote()
        advogado = self.advogado.get()
        destino = self.agenda.get().strip()
        arquivo = self.credencial
        if not lote or not destino or not arquivo:
            return
        if destino.casefold() == "primary":
            self._status("Informe o ID da agenda compartilhada pelo advogado.", erro=True)
            return
        if not messagebox.askyesno(
            "Confirmar exportação",
            f"Enviar {len(lote)} audiência(s) de {advogado} para a agenda “{destino}”?\n\n"
            "Os eventos incluem o número do processo e os nomes das partes.",
            parent=self,
        ):
            return
        def enviar(progresso):
            with criar_servico(arquivo) as servico:
                return exportar(servico, destino, lote, progresso)

        self._trabalho(
            enviar, lambda resultado, erro: self._exportacao_pronta(advogado, destino, resultado, erro),
            "Exportando audiências…", progresso=True,
        )

    def _exportacao_pronta(self, advogado, destino, resultado, erro):
        if erro:
            mensagem = str(erro) if isinstance(erro, ErroCredencial) else "Não foi possível iniciar a exportação."
            self._status(mensagem, erro=True)
            return
        if resultado.criados or resultado.existentes:
            self.agendas[normalizar(advogado)] = destino
            self.prefs["calendarios_por_advogado"] = self.agendas
            self._salvar_preferencias()
        total_falhas = len(resultado.falhas)
        resumo = f"{resultado.criados} criadas · {resultado.existentes} já existiam · {total_falhas} falharam"
        self._status(resumo, erro=bool(total_falhas))
        if total_falhas:
            detalhes = "\n".join(f"Linha {linha} · {motivo}" for linha, motivo in resultado.falhas[:10])
            if total_falhas > 10:
                detalhes += f"\nMais {total_falhas - 10} falhas."
            messagebox.showwarning("Resultado da exportação", f"{resumo}\n\n{detalhes}", parent=self)

    def _pedir_fechamento(self):
        if self.exportando or self.bloqueado:
            self._status("Aguarde a operação em andamento.")
            return
        self.fechar()

    def fechar(self):
        if self.atualizador:
            self.atualizador.parar()
        self.destroy()


def abrir_app():
    Janela().mainloop()
