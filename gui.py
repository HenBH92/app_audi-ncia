"""Interface Windows da Agenda de Audiências VLF."""

import sys
import webbrowser
from pathlib import Path
from tkinter import StringVar, filedialog, messagebox, ttk
from tkinter.font import Font, nametofont

import customtkinter as ctk
from PIL import Image

from app_info import APP_NOME, APP_VERSAO, EMAIL_CONTA_SERVICO, pasta_dados, recurso
from app_scheduler import ErroPlanilha, exportar, ler_planilha, primeiro_nome
from atualizacao_ui import ControladorAtualizacao
from cores import (
    COR_AZUL, COR_AZUL_CLARO, COR_BORDA_CARD, COR_FUNDO, COR_FUNDO_CARD,
    COR_FUNDO_LINHA, COR_HOVER_NEUTRO, COR_LARANJA, COR_PERIGO,
    COR_PRIMARIA, COR_PRIMARIA_HOVER, COR_TEXTO_SUAVE,
)
from google_calendar import ErroCredencial, caminho_chave, criar_servico
from persistencia import gravar_json_atomico, ler_preferencias
from trabalho_ui import executar_em_segundo_plano


MARCADO, VAZIO = "☑", "☐"
SEM_ADVOGADO = "Selecione o advogado"


def carregar_preferencias(configuracao, legado):
    prefs = ler_preferencias(configuracao)
    antigas = ler_preferencias(legado)
    prefs.setdefault("calendario_id", antigas.get("calendar_id", ""))
    prefs.setdefault("advogado", antigas.get("advogado", ""))
    return prefs


class Janela(ctk.CTk):
    def __init__(self, *, atualizacoes=True, configuracao=None):
        ctk.set_appearance_mode("light")
        ctk.ThemeManager.theme["CTkFont"]["family"] = "Segoe UI"
        fonte_titulo = "Segoe UI"
        if ctk.FontManager.windows_load_font(str(recurso("fontes/OpenSans-Bold.ttf")), enumerable=True):
            fonte_titulo = "Open Sans"
        super().__init__(fg_color=COR_FUNDO)
        nametofont("TkDefaultFont", root=self).configure(family="Segoe UI")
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
        local = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
        legado = local / "config.json"
        if local.name.casefold() == "current" and not legado.is_file():
            legado = local.parent / "config.json"
        self.prefs = carregar_preferencias(self.configuracao, legado)
        self.janela_ajuda = None
        self.audiencias, self.problemas = (), ()
        self.registros = {}
        self.planilha = StringVar(self)
        self.advogado = StringVar(self, value=SEM_ADVOGADO)
        destino = self.prefs["calendario_id"]
        self.agenda = StringVar(self, value=destino if isinstance(destino, str) else "")
        self.status = StringVar(self, value="Selecione uma planilha para começar.")
        self._construir(fonte_titulo)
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

    def _construir(self, fonte_titulo):
        topo = ctk.CTkFrame(self, fg_color=COR_AZUL, corner_radius=0)
        topo.pack(fill="x")
        linha = ctk.CTkFrame(topo, fg_color="transparent")
        linha.pack(fill="x", padx=24, pady=10)
        linha.grid_columnconfigure((0, 2), weight=1, uniform="laterais")
        with Image.open(recurso("logo_VLF.png"), formats=("PNG",)) as imagem:
            logo = ctk.CTkImage(imagem.copy(), size=(145, round(145 * imagem.height / imagem.width)))
        placa = ctk.CTkFrame(linha, fg_color=COR_FUNDO_CARD, corner_radius=8)
        placa.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(placa, text="", image=logo).pack(padx=10, pady=5)
        ctk.CTkLabel(
            linha, text=APP_NOME, text_color="white",
            font=ctk.CTkFont(family=fonte_titulo, size=30, weight="bold"),
        ).grid(row=0, column=1, padx=16)
        ctk.CTkFrame(topo, fg_color=COR_LARANJA, width=40, height=3, corner_radius=0).pack()

        rodape = ctk.CTkFrame(self, fg_color=COR_FUNDO_CARD, corner_radius=0)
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
        self.progresso = ctk.CTkProgressBar(acoes, width=116, progress_color=COR_AZUL)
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
            border_color=COR_BORDA_CARD, button_color=COR_AZUL_CLARO, button_hover_color=COR_HOVER_NEUTRO,
            fg_color=COR_FUNDO_CARD, text_color=COR_AZUL,
        )
        self.combo_advogado.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(0, 12), pady=(0, 6))
        self._rotulo(quadro, "E-mail ou ID da agenda").grid(row=2, column=0, sticky="w", padx=12, pady=(0, 8))
        self.campo_agenda = ctk.CTkEntry(
            quadro, textvariable=self.agenda, border_color=COR_BORDA_CARD, fg_color="white",
        )
        self.campo_agenda.grid(row=2, column=1, sticky="ew", padx=(0, 8), pady=(0, 8))
        self.campo_agenda.bind("<FocusOut>", self._salvar_agenda)
        self.btn_ajuda = self._botao(quadro, "Como configurar o Google Agenda", self._ajuda_calendario)
        self.btn_ajuda.grid(row=2, column=2, sticky="ew", padx=(0, 12), pady=(0, 8))

    def _construir_tabela(self, pai):
        quadro = self._quadro(pai)
        quadro.pack(fill="both", expand=True)
        barra = ctk.CTkFrame(quadro, fg_color="transparent")
        barra.pack(fill="x", padx=12, pady=(8, 5))
        self._rotulo(barra, "Audiências", titulo=True).pack(side="left")
        self.contagem = ctk.CTkLabel(barra, text="0 para exportar", text_color=COR_TEXTO_SUAVE)
        self.contagem.pack(side="left", padx=10)
        self.btn_excluir = self._botao(barra, "Excluir selecionados", self._excluir_selecionados)
        self.btn_excluir.pack(side="right")

        tabela = ctk.CTkFrame(quadro, fg_color="transparent")
        tabela.pack(fill="both", expand=True, padx=12, pady=(0, 5))
        tabela.grid_columnconfigure(0, weight=1)
        tabela.grid_rowconfigure(0, weight=1)
        colunas = (
            ("excluir", "Excluir?", 76, False), ("data", "Data", 102, False), ("hora", "Hora", 80, False),
            ("movimento", "Movimentação", 163, True), ("cliente", "Cliente", 135, True),
            ("outra", "Outra parte", 135, True), ("processo", "Processo", 202, True),
            ("presencial", "Presencial?", 98, False),
        )
        self.estilo.theme_use("clam")
        self.estilo.configure("Agenda.Treeview", rowheight=34, font=("Segoe UI", 12), borderwidth=0,
                              background="white", fieldbackground="white")
        self.estilo.configure("Agenda.Treeview.Heading", background=COR_AZUL_CLARO,
                              foreground=COR_AZUL, font=("Segoe UI", 11, "bold"), padding=(6, 5))
        self.estilo.map("Agenda.Treeview.Heading", background=[("active", COR_HOVER_NEUTRO)])
        self.estilo.map("Agenda.Treeview", background=[("selected", COR_AZUL)],
                        foreground=[("selected", "white")])
        self.tabela = ttk.Treeview(tabela, style="Agenda.Treeview", show="headings",
                                   columns=[coluna[0] for coluna in colunas])
        for chave, nome, largura, expandir in colunas:
            self.tabela.heading(chave, text=nome)
            self.tabela.column(chave, width=largura, minwidth=largura if not expandir else 75,
                               stretch=expandir, anchor="w" if expandir else "center")
        self.tabela.tag_configure("alternada", background=COR_FUNDO_LINHA)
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
        self.tabela.bind("<space>", lambda _: self._alternar(self.tabela.focus(), "excluir"))
        self.tabela.bind("<KeyPress-p>", lambda _: self._alternar(self.tabela.focus(), "presencial"))
        ctk.CTkLabel(
            quadro, text="Marque as linhas em Excluir? e clique em Excluir selecionados. Use P para marcar presença física.",
            text_color=COR_TEXTO_SUAVE, font=ctk.CTkFont(size=11),
        ).pack(anchor="w", padx=12, pady=(0, 5))

    def _salvar_preferencias(self):
        try:
            gravar_json_atomico(self.configuracao, self.prefs)
        except OSError:
            self._status("Não foi possível guardar as preferências neste computador.", erro=True)

    def _salvar_agenda(self, _evento=None):
        destino = self.agenda.get().strip()
        if self.prefs["calendario_id"] != destino:
            self.prefs["calendario_id"] = destino
            self._salvar_preferencias()

    def _status(self, texto, *, erro=False):
        self.indicador.configure(text_color=COR_PERIGO if erro else COR_TEXTO_SUAVE)
        self.status.set(texto)

    def _sincronizar_controles(self):
        livre = not (self.ocupado or self.bloqueado)
        for botao in (self.btn_planilha, self.btn_ajuda, self.btn_atualizar):
            botao.configure(state="normal" if livre else "disabled")
        self.combo_advogado.configure(state="readonly" if livre and self.combo_advogado.cget("values") else "disabled")
        self.campo_agenda.configure(state="normal" if livre else "disabled")
        self.btn_excluir.configure(state="normal" if livre and self.registros else "disabled")
        pode_exportar = livre and self.agenda.get().strip() and self.registros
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
        opcoes = sorted({primeiro_nome(item.advogado) for item in (*self.audiencias, *self.problemas)})
        self.combo_advogado.configure(values=opcoes)
        salvo = self.prefs.get("advogado")
        salvo = primeiro_nome(salvo) if isinstance(salvo, str) else ""
        self._mostrar_advogado(salvo if salvo in opcoes else next(iter(opcoes), SEM_ADVOGADO))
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

    def _preencher_tabela(self):
        self.tabela.delete(*self.tabela.get_children())
        self.registros.clear()
        nome = self.advogado.get()
        audiencias = {item.linha: item for item in self.audiencias if item.advogado.startswith(nome)}
        problemas = {item.linha: item for item in self.problemas if item.advogado.startswith(nome)}
        for indice, linha in enumerate(sorted(audiencias.keys() | problemas.keys())):
            chave = str(linha)
            if linha in problemas:
                valores = ("—", "", "", f"Linha {linha} · {problemas[linha].motivo}", "", "", "", "—")
                tags = ("incorreta",)
            else:
                item = audiencias[linha]
                self.registros[chave] = item
                hora = item.inicio.time().isoformat(timespec="seconds" if item.inicio.second else "minutes")
                valores = (VAZIO, item.inicio.strftime("%d/%m/%Y"), hora,
                           item.movimento, item.cliente, item.outra_parte, item.processo, VAZIO)
                tags = ("alternada",) if indice % 2 else ()
            self.tabela.insert("", "end", iid=chave, values=valores, tags=tags)
        self._atualizar_contagem()

    def _clicar_tabela(self, evento):
        if self.tabela.identify_region(evento.x, evento.y) == "cell":
            coluna = {"#1": "excluir", "#8": "presencial"}.get(self.tabela.identify_column(evento.x))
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

    def _excluir_selecionados(self):
        excluidos = [item for item in self.registros if self.tabela.set(item, "excluir") == MARCADO]
        for item in excluidos:
            self.tabela.delete(item)
            del self.registros[item]
        self._atualizar_contagem()
        self._sincronizar_controles()

    def _lote(self):
        return tuple((audiencia, self.tabela.set(item, "presencial") == MARCADO)
                     for item, audiencia in self.registros.items())

    def _atualizar_contagem(self):
        pendentes = len(self.tabela.get_children()) - len(self.registros)
        aviso = f" · {pendentes} com pendência" if pendentes else ""
        self.contagem.configure(text=f"{len(self.registros)} para exportar{aviso}")

    def _ajuda_calendario(self):
        if self.janela_ajuda is not None and self.janela_ajuda.winfo_exists():
            self.janela_ajuda.focus()
            return
        ajuda = self.janela_ajuda = ctk.CTkToplevel(self, fg_color=COR_FUNDO)
        ajuda.title("Como configurar o Google Agenda")
        ajuda.transient(self)
        ajuda.bind("<Escape>", lambda _: ajuda.destroy())
        largura = 860

        self._rotulo(ajuda, "Compartilhe sua agenda", titulo=True).pack(anchor="w", padx=20, pady=(16, 4))
        abertura = ctk.CTkFrame(ajuda, fg_color="transparent")
        abertura.pack(anchor="w", padx=20)
        self._rotulo(abertura, "1. Abra o Google Agenda no computador.").pack(side="left")
        url_agenda = "https://calendar.google.com/calendar/"
        ttk.Button(
            abertura, text=url_agenda, cursor="hand2", command=lambda: webbrowser.open_new_tab(url_agenda),
        ).pack(side="left", padx=(8, 0))
        passos = (
            "Em Minhas agendas, clique nos três pontos ao lado "
            "da agenda que você usa e abra Configurações e compartilhamento.\n\n"
            "2. Em Compartilhado com, clique em Adicionar participantes e grupos e cole o e-mail abaixo. "
            "Escolha Fazer alterações e ver detalhes do evento e clique em Enviar."
        )
        ctk.CTkLabel(ajuda, text=passos, text_color=COR_PRIMARIA, justify="left", wraplength=largura).pack(
            anchor="w", padx=20,
        )
        linha = ctk.CTkFrame(ajuda, fg_color="transparent")
        linha.pack(fill="x", padx=20, pady=8)
        email = ctk.CTkEntry(linha, width=490, border_color=COR_BORDA_CARD)
        email.insert(0, EMAIL_CONTA_SERVICO)
        email.configure(state="readonly")
        email.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def copiar_conta():
            self.clipboard_clear()
            self.clipboard_append(EMAIL_CONTA_SERVICO)
            copiar.configure(text="Copiado")

        copiar = self._botao(linha, "Copiar", copiar_conta)
        copiar.pack(side="right")
        ctk.CTkLabel(
            ajuda, text="3. Na mesma tela, role até Integrar agenda, copie o valor logo abaixo de ID da agenda "
            "e cole no campo E-mail ou ID da agenda do aplicativo. Na agenda principal, o ID normalmente "
            "é o e-mail da conta Google.",
            text_color=COR_PRIMARIA, justify="left", wraplength=largura,
        ).pack(anchor="w", padx=20, pady=(0, 12))
        exemplo = ctk.CTkFrame(ajuda, fg_color=COR_FUNDO_CARD, border_width=1, border_color=COR_BORDA_CARD)
        exemplo.pack(fill="x", padx=20, pady=(0, 12))
        self._rotulo(exemplo, "Integrar agenda", titulo=True).pack(anchor="w", padx=12, pady=(8, 0))
        self._rotulo(exemplo, "ID da agenda · agenda@example.com").pack(anchor="w", padx=12, pady=(0, 8))
        self._botao(ajuda, "Fechar", ajuda.destroy).pack(anchor="e", padx=20, pady=(0, 16))

    def _exportar(self):
        lote = self._lote()
        advogado = self.advogado.get()
        destino = self.agenda.get().strip()
        if self.ocupado or self.bloqueado or not lote or not destino:
            return
        if destino.casefold() in {"primary", EMAIL_CONTA_SERVICO.casefold()}:
            self._status("Informe o ID da sua agenda no Google Agenda.", erro=True)
            return
        self.prefs.update(advogado=advogado, calendario_id=destino)
        self._salvar_preferencias()

        def enviar(progresso):
            arquivo = caminho_chave(self.prefs.get("credencial_google"))
            with criar_servico(arquivo) as servico:
                return exportar(servico, destino, lote, progresso)

        self._trabalho(
            enviar, self._exportacao_pronta,
            "Exportando audiências…", progresso=True,
        )

    def _exportacao_pronta(self, resultado, erro):
        if erro:
            mensagem = str(erro) if isinstance(erro, ErroCredencial) else "Não foi possível iniciar a exportação."
            self._status(mensagem, erro=True)
            return
        total_falhas = len(resultado.falhas)
        resumo = f"{resultado.criados} criadas · {total_falhas} falharam"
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
        self._salvar_agenda()
        if self.atualizador:
            self.atualizador.parar()
        self.destroy()


def abrir_app():
    Janela().mainloop()
