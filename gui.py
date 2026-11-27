import os
import sys
import json
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, StringVar, Scrollbar, VERTICAL, END
from tkinter.ttk import Combobox, Treeview, Style
from PIL import Image, ImageTk
import pandas as pd
from datetime import datetime
import re
from app_scheduler import processar_planilha

# Cores e fontes padrão
COR_PRINCIPAL = "#1c1448"
COR_HOVER = "#2e2070"
COR_FUNDO = "white"
FONTE_PADRAO = ("Arial Nova", 11)

def _get_config_path():
    if getattr(sys, 'frozen', False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, 'config.json')


def _load_config():
    try:
        with open(_get_config_path(), 'r', encoding='utf-8') as arquivo:
            data = json.load(arquivo)
            return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception:
        return {}


def _save_config(data):
    try:
        with open(_get_config_path(), 'w', encoding='utf-8') as arquivo:
            json.dump(data, arquivo, ensure_ascii=False, indent=2)
    except Exception:
        pass


def abrir_app():
    app = tk.Tk()
    app.title("Agenda de Audiências - VLF")
    app.geometry("1100x700")
    app.minsize(900, 600)
    app.configure(bg=COR_FUNDO)

    style = Style()
    style.configure("Treeview", font=FONTE_PADRAO, rowheight=26)
    style.configure("Treeview.Heading", font=(FONTE_PADRAO[0], 11, "bold"))

    if hasattr(sys, '_MEIPASS'):
        caminho_icone = os.path.join(sys._MEIPASS, 'vlf_icon.ico')
        caminho_logo = os.path.join(sys._MEIPASS, 'logo_VLF.png')
    else:
        caminho_icone = 'vlf_icon.ico'
        caminho_logo = 'logo_VLF.png'

    try:
        app.iconbitmap(caminho_icone)
    except Exception as e:
        print("Erro ao definir ícone:", e)

    frame = tk.Frame(app, bg=COR_FUNDO, padx=12, pady=12)
    frame.grid(row=0, column=0, sticky="nsew")
    app.grid_rowconfigure(0, weight=1)
    app.grid_columnconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    # Logo
    try:
        imagem_logo_original = Image.open(caminho_logo)
        label_logo = tk.Label(frame, bg=COR_FUNDO)
        label_logo.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        def redimensionar_logo(event=None):
            largura_disponivel = frame.winfo_width()
            if largura_disponivel <= 1:
                return
            max_largura = int(largura_disponivel * 0.35)
            max_largura = min(max_largura, 240)
            max_largura = max(max_largura, 140)
            proporcao = imagem_logo_original.height / imagem_logo_original.width
            nova_largura = max_largura
            nova_altura = int(nova_largura * proporcao)
            imagem_logo = imagem_logo_original.resize((nova_largura, nova_altura), Image.Resampling.LANCZOS)
            imagem_tk = ImageTk.PhotoImage(imagem_logo)
            label_logo.configure(image=imagem_tk)
            label_logo.image = imagem_tk

        frame.bind("<Configure>", redimensionar_logo)
        app.after(50, redimensionar_logo)
    except Exception as e:
        print("Erro ao carregar a logo:", e)

    # Seleção de planilha
    linha1 = tk.Frame(frame, bg=COR_FUNDO)
    linha1.grid(row=1, column=0, sticky="ew", pady=8)
    linha1.grid_columnconfigure(1, weight=1)

    tk.Label(linha1, text="Planilha:", bg=COR_FUNDO, font=FONTE_PADRAO).grid(row=0, column=0, sticky="w")
    entry_planilha = tk.Entry(linha1, font=FONTE_PADRAO)
    entry_planilha.grid(row=0, column=1, padx=5, sticky="ew")

    def selecionar_planilha():
        planilha = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
        if planilha:
            entry_planilha.delete(0, END)
            entry_planilha.insert(0, planilha)
            carregar_nomes_advogados(planilha)

    tk.Button(linha1, text="📁 Selecionar", command=selecionar_planilha,
              bg=COR_PRINCIPAL, fg="white", activebackground=COR_HOVER, font=FONTE_PADRAO).grid(row=0, column=2, sticky="e")

    # Advogado
    linha2 = tk.Frame(frame, bg=COR_FUNDO)
    linha2.grid(row=2, column=0, sticky="ew", pady=8)
    linha2.grid_columnconfigure(1, weight=1)

    tk.Label(linha2, text="Advogado:", bg=COR_FUNDO, font=FONTE_PADRAO).grid(row=0, column=0, sticky="w")
    selected_advogado = StringVar()
    combobox_advogado = Combobox(linha2, textvariable=selected_advogado, state="readonly", font=FONTE_PADRAO)
    combobox_advogado.grid(row=0, column=1, padx=5, sticky="ew")

    def on_advogado_selected(event=None):
        exibir_audiencias()
        salvar_advogado()

    combobox_advogado.bind("<<ComboboxSelected>>", on_advogado_selected)

    config = _load_config()

    # Calendar ID
    linha3 = tk.Frame(frame, bg=COR_FUNDO)
    linha3.grid(row=3, column=0, sticky="ew", pady=8)
    linha3.grid_columnconfigure(1, weight=1)

    tk.Label(linha3, text="E-mail do Calendário:", bg=COR_FUNDO, font=FONTE_PADRAO).grid(row=0, column=0, sticky="w")
    entry_calendar_id = tk.Entry(linha3, font=FONTE_PADRAO)
    entry_calendar_id.grid(row=0, column=1, padx=5, sticky="ew")
    if config.get('calendar_id'):
        entry_calendar_id.insert(0, config.get('calendar_id'))

    # Lista de audiências (Treeview)
    tk.Label(frame, text="Audiências que serão exportadas:", bg=COR_FUNDO, font=FONTE_PADRAO).grid(row=4, column=0, sticky="w", pady=(10, 2))

    tree_frame = tk.Frame(frame, bg=COR_FUNDO)
    tree_frame.grid(row=5, column=0, sticky="nsew")
    tree_frame.grid_rowconfigure(0, weight=1)
    tree_frame.grid_columnconfigure(0, weight=1)
    frame.grid_rowconfigure(5, weight=1)

    colunas = ("Excluir?", "Data", "Hora", "Movimentação", "Cliente", "Outra Parte", "Presencial?")
    tree = Treeview(tree_frame, columns=colunas, show='headings', height=12)
    for col in colunas:
        tree.heading(col, text=col)
        tree.column(col, anchor="center")

    tree.grid(row=0, column=0, sticky="nsew")
    scrollbar = Scrollbar(tree_frame, orient=VERTICAL, command=tree.yview)
    scrollbar.grid(row=0, column=1, sticky="ns")
    tree.configure(yscrollcommand=scrollbar.set)

    def ajustar_colunas(event=None):
        largura_total = tree.winfo_width()
        if largura_total <= 1:
            return
        fixed = {"Excluir?": 70, "Data": 90, "Hora": 80, "Presencial?": 90}
        restante = max(largura_total - sum(fixed.values()), 200)
        flex_cols = ["Movimentação", "Cliente", "Outra Parte"]
        largura_flex = max(restante // len(flex_cols), 100)

        for col, size in fixed.items():
            tree.column(col, width=size, stretch=False)
        for col in flex_cols:
            tree.column(col, width=largura_flex, stretch=True)

    app.after(50, ajustar_colunas)

    tree.tag_configure("odd", background="#f4f6fb")
    tree.tag_configure("even", background="white")
    tree.tag_configure("presencial", background="#e8f5e9")

    CHECKED = "☑"
    UNCHECKED = "☐"

    def set_row_tags(item, is_presencial):
        tags = tree.item(item, "tags") or ()
        base = "odd" if "odd" in tags else "even"
        new_tags = [base]
        if is_presencial:
            new_tags.append("presencial")
        tree.item(item, tags=new_tags)

    def toggle_flags(event):
        item = tree.identify_row(event.y)
        col = tree.identify_column(event.x)
        if col == '#7' and item:
            atual = tree.set(item, "Presencial?")
            novo = CHECKED if atual != CHECKED else UNCHECKED
            tree.set(item, "Presencial?", novo)
            set_row_tags(item, novo == CHECKED)
        elif col == '#1' and item:
            atual = tree.set(item, "Excluir?")
            tree.set(item, "Excluir?", CHECKED if atual != CHECKED else UNCHECKED)

    tree.bind("<Button-1>", toggle_flags)

    def auto_ajustar_coluna(event):
        if tree.identify_region(event.x, event.y) != "heading":
            return
        col_id = tree.identify_column(event.x)
        if not col_id:
            return
        col_index = int(col_id.replace("#", "")) - 1
        if col_index < 0 or col_index >= len(colunas):
            return
        col_name = colunas[col_index]

        body_font = tkfont.Font(font=style.lookup("Treeview", "font"))
        header_font = tkfont.Font(font=style.lookup("Treeview.Heading", "font"))
        max_width = header_font.measure(col_name) + 20
        for item in tree.get_children():
            value = tree.set(item, col_name)
            max_width = max(max_width, body_font.measure(value) + 20)
        tree.column(col_name, width=max_width)

    tree.bind("<Double-1>", auto_ajustar_coluna)

    def excluir_selecionados():
        itens_para_excluir = [
            item for item in tree.get_children()
            if tree.set(item, "Excluir?") == CHECKED
        ]
        for item in itens_para_excluir:
            tree.delete(item)

    def show_toast(message, kind="info"):
        colors = {
            "info": "#2e2070",
            "success": "#1b7f3c",
            "error": "#a32020",
            "warning": "#b26a00"
        }
        bg = colors.get(kind, "#2e2070")
        toast = tk.Toplevel(app)
        toast.overrideredirect(True)
        toast.attributes("-topmost", True)

        frame_toast = tk.Frame(toast, bg=bg, padx=12, pady=8)
        frame_toast.pack(fill="both", expand=True)
        label = tk.Label(frame_toast, text=message, bg=bg, fg="white", font=FONTE_PADRAO)
        label.pack()

        app.update_idletasks()
        toast.update_idletasks()
        x = app.winfo_rootx() + app.winfo_width() - toast.winfo_reqwidth() - 20
        y = app.winfo_rooty() + app.winfo_height() - toast.winfo_reqheight() - 20
        toast.geometry(f"+{x}+{y}")

        toast.after(2500, toast.destroy)

    botoes_frame = tk.Frame(frame, bg=COR_FUNDO)
    botoes_frame.grid(row=6, column=0, sticky="ew", pady=(10, 0))
    botoes_frame.grid_columnconfigure(0, weight=0)
    botoes_frame.grid_columnconfigure(1, weight=1)

    btn_excluir = tk.Button(botoes_frame, text="🗑 Excluir selecionados", command=excluir_selecionados,
                            bg="#a32020", fg="white", activebackground="#d13a3a", font=FONTE_PADRAO)
    btn_excluir.grid(row=0, column=0, sticky="w")

    # Execução
    def executar():
        advogado = selected_advogado.get()
        planilha = entry_planilha.get()
        calendar_id = entry_calendar_id.get()

        if not advogado or not planilha or not calendar_id:
            show_toast("Preencha todos os campos.", "warning")
            return

        presenciais = set()
        selecionados = []
        for item in tree.get_children():
            try:
                row_index = int(item)
            except ValueError:
                row_index = item
            selecionados.append(row_index)
            if tree.set(item, "Presencial?") == CHECKED:
                presenciais.add(row_index)

        resultado = processar_planilha(advogado, planilha, calendar_id, presenciais, selecionados)
        if "Erro" in resultado:
            show_toast(resultado, "error")
        else:
            show_toast(resultado, "success")

        config['calendar_id'] = calendar_id
        config['advogado'] = advogado
        _save_config(config)

    # Botão Executar
    btn_exec = tk.Button(botoes_frame, text="▶ Executar", command=executar,
                         bg=COR_PRINCIPAL, fg="white", activebackground=COR_HOVER, font=(FONTE_PADRAO[0], 12, "bold"))
    btn_exec.grid(row=0, column=1, padx=(12, 0), sticky="ew")

    # Funções de preenchimento
    df_global = {"df": None}

    def carregar_nomes_advogados(planilha):
        try:
            df = pd.read_excel(planilha)
            df_global["df"] = df

            nomes = df['Advogado'].dropna().astype(str)
            primeiros = []
            for nome in nomes:
                primeiro = re.sub(r'[^A-Za-zÀ-ÖØ-öø-ÿ]', '', nome.split()[0])
                if primeiro.lower() not in ['correspondente', 'sem'] and primeiro not in primeiros:
                    primeiros.append(primeiro)
            primeiros.sort()
            combobox_advogado['values'] = primeiros
            if primeiros:
                advogado_salvo = config.get('advogado')
                if advogado_salvo in primeiros:
                    selected_advogado.set(advogado_salvo)
                else:
                    selected_advogado.set(primeiros[0])
                exibir_audiencias()
        except Exception as e:
            messagebox.showerror("Erro ao carregar advogados", str(e))

    def exibir_audiencias():
        advogado = selected_advogado.get()
        df = df_global["df"]
        if not advogado or df is None:
            return

        for i in tree.get_children():
            tree.delete(i)

        filtrado = df[df['Advogado'].fillna('').astype(str).str.startswith(advogado)]

        for linha_idx, (idx, row) in enumerate(filtrado.iterrows()):
            data_br = ''
            if pd.notnull(row.get('Prazo')):
                try:
                    data = pd.to_datetime(row.get('Prazo'))
                    data_br = data.strftime('%d/%m/%Y')
                except:
                    data_br = str(row.get('Prazo'))

            base_tag = "odd" if linha_idx % 2 else "even"
            tree.insert('', END, iid=str(idx), values=(
                UNCHECKED,
                data_br,
                str(row.get('Hora', '')),
                str(row.get('Movimentação', '')),
                str(row.get('Cliente', '')),
                str(row.get('Outra Parte', '')),
                UNCHECKED
            ), tags=(base_tag,))

    def salvar_email(event=None):
        config['calendar_id'] = entry_calendar_id.get()
        _save_config(config)

    def salvar_advogado(event=None):
        config['advogado'] = selected_advogado.get()
        _save_config(config)

    entry_calendar_id.bind("<FocusOut>", salvar_email)
    # bind já feito em on_advogado_selected

    app.mainloop()


if __name__ == "__main__":
    abrir_app()
