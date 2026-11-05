from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from bs4 import BeautifulSoup
import customtkinter as ctk
import urllib.request
import io
import re

from pre_notacp import PreNota

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
    KeepTogether,
    Image as RLImage
)
from PIL import Image as PILImage

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class EditorHtmlPedidosApp(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("Editor e Gerador de Pedidos Parciais")
        self.geometry("1150x780")
        self.minsize(1000, 680)

        self.pedido_objeto = None
        self.todos_arquivos_locais = []

        # Estado global de produtos e parciais
        self.produtos_principais = []  # Itens que permanecem no pedido principal
        self.pedidos_parciais = {}     # {'Parcial 1': [list_of_items], 'Parcial 2': ...}
        self.contador_parciais = 0
        self.itens_marcados_principal = {}  # {codigo: True/False}
        self.sort_state_principal = {}

        self._criar_layout()
        self._atualizar_lista_arquivos_locais()
        self._iniciar_monitoramento_pasta()

    def _criar_layout(self):
        # Cabeçalho
        self.header_frame = ctk.CTkFrame(self, corner_radius=0)
        self.header_frame.pack(fill="x", padx=0, pady=0)

        self.lbl_titulo = ctk.CTkLabel(
            self.header_frame,
            text="EDITOR E DIVISOR DE PEDIDOS PARCIAIS",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self.lbl_titulo.pack(pady=12)

        # Container Principal
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True, padx=15, pady=10)

        # Painel Esquerdo: Busca de HTMLs
        self.left_frame = ctk.CTkFrame(self.main_container, width=320)
        self.left_frame.pack(side="left", fill="both", padx=(0, 10), pady=0)

        ctk.CTkLabel(
            self.left_frame,
            text="1. Localizar Pedido",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(12, 4))

        self.var_busca = tk.StringVar()
        self.var_busca.trace_add("write", lambda *args: self._filtrar_lista())
        self.entry_busca = ctk.CTkEntry(
            self.left_frame,
            textvariable=self.var_busca,
            placeholder_text="Buscar número...",
        )
        self.entry_busca.pack(fill="x", padx=15, pady=(0, 8))

        frame_head_lista = ctk.CTkFrame(self.left_frame, fg_color="transparent")
        frame_head_lista.pack(fill="x", padx=15, pady=(4, 4))

        ctk.CTkLabel(
            frame_head_lista,
            text="Arquivos (pedidos/)",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(side="left")

        btn_refresh = ctk.CTkButton(
            frame_head_lista,
            text="🔄",
            width=28,
            height=24,
            fg_color="#3a3d42",
            hover_color="#50545b",
            font=ctk.CTkFont(size=12),
            command=self._atualizar_lista_arquivos_locais
        )
        btn_refresh.pack(side="right")

        self.frame_lista_locais = ctk.CTkScrollableFrame(self.left_frame)
        self.frame_lista_locais.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        self.btn_abrir_selecionado = ctk.CTkButton(
            self.left_frame,
            text="📂 Abrir Pedido",
            height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._abrir_html_selecionado,
        )
        self.btn_abrir_selecionado.pack(fill="x", padx=15, pady=(0, 15))

        # Painel Direito: Abas (Notebook)
        self.right_frame = ctk.CTkFrame(self.main_container)
        self.right_frame.pack(side="right", fill="both", expand=True)

        # Topo de Ações Globais
        self.frame_topo_acoes = ctk.CTkFrame(self.right_frame, fg_color="transparent")
        self.frame_topo_acoes.pack(fill="x", padx=15, pady=(10, 5))

        self.lbl_arquivo_aberto = ctk.CTkLabel(
            self.frame_topo_acoes,
            text="Nenhum arquivo aberto",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="gray",
        )
        self.lbl_arquivo_aberto.pack(side="left")

        self.btn_gerar_todos_pdfs = ctk.CTkButton(
            self.frame_topo_acoes,
            text="📄 Gerar Todos os PDFs",
            fg_color="#1f6aa5",
            hover_color="#144870",
            height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._gerar_todos_pdfs,
        )
        self.btn_gerar_todos_pdfs.pack(side="right", padx=(5, 0))

        self.btn_salvar_html_principal = ctk.CTkButton(
            self.frame_topo_acoes,
            text="💾 Salvar HTML Editado",
            fg_color="#2b8a3e",
            hover_color="#1e632c",
            height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._salvar_novo_html,
        )
        self.btn_salvar_html_principal.pack(side="right")

        # Tabview/Notebook do CustomTkinter
        self.tabview = ctk.CTkTabview(self.right_frame)
        self.tabview.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Criar a primeira aba fixa
        self.tab_principal = self.tabview.add("Pedido Principal")
        self._montar_aba_principal(self.tab_principal)

    def _montar_aba_principal(self, parent):
        frame_bar_top = ctk.CTkFrame(parent, fg_color="transparent")
        frame_bar_top.pack(fill="x", padx=5, pady=5)

        btn_marcar = ctk.CTkButton(
            frame_bar_top,
            text="Marcar Todos",
            width=110, height=26,
            fg_color="#3a3d42", hover_color="#50545b",
            font=ctk.CTkFont(size=11),
            command=self._marcar_todos_principal
        )
        btn_marcar.pack(side="left", padx=(0, 5))

        btn_desmarcar = ctk.CTkButton(
            frame_bar_top,
            text="Desmarcar Todos",
            width=110, height=26,
            fg_color="#3a3d42", hover_color="#50545b",
            font=ctk.CTkFont(size=11),
            command=self._desmarcar_todos_principal
        )
        btn_desmarcar.pack(side="left", padx=(0, 10))

        # Botão Ação Chave: Mover selecionados para um novo Pedido Parcial
        btn_criar_parcial = ctk.CTkButton(
            frame_bar_top,
            text="➕ Mover Marcados p/ Pedido Parcial",
            fg_color="#d97706", hover_color="#b45309",
            height=26, font=ctk.CTkFont(size=11, weight="bold"),
            command=self._mover_marcados_para_novo_parcial
        )
        btn_criar_parcial.pack(side="left")

        # Campo de Busca de Itens
        self.var_busca_item_p = tk.StringVar()
        self.var_busca_item_p.trace_add("write", lambda *args: self._filtrar_tabela_principal())
        entry_b = ctk.CTkEntry(
            frame_bar_top,
            textvariable=self.var_busca_item_p,
            placeholder_text="🔍 Buscar item...",
            width=170, height=26, font=ctk.CTkFont(size=11)
        )
        entry_b.pack(side="right")

        # Tabela Principal (Treeview)
        colunas = ("sel", "codigo", "descricao", "qtde", "preco", "subtotal")
        self.tree_principal = ttk.Treeview(parent, columns=colunas, show="headings")

        self.tree_principal.heading("sel", text="Mover?")
        self.tree_principal.heading("codigo", text="Código", command=lambda: self._ordenar_coluna_principal("codigo"))
        self.tree_principal.heading("descricao", text="Descrição", command=lambda: self._ordenar_coluna_principal("descricao"))
        self.tree_principal.heading("qtde", text="Qtd", command=lambda: self._ordenar_coluna_principal("qtde"))
        self.tree_principal.heading("preco", text="Preço Líq.", command=lambda: self._ordenar_coluna_principal("preco"))
        self.tree_principal.heading("subtotal", text="Subtotal", command=lambda: self._ordenar_coluna_principal("subtotal"))

        self.tree_principal.column("sel", width=65, anchor="center")
        self.tree_principal.column("codigo", width=100, anchor="center")
        self.tree_principal.column("descricao", width=280, anchor="w")
        self.tree_principal.column("qtde", width=50, anchor="center")
        self.tree_principal.column("preco", width=85, anchor="e")
        self.tree_principal.column("subtotal", width=95, anchor="e")

        sc = ttk.Scrollbar(parent, orient="vertical", command=self.tree_principal.yview)
        self.tree_principal.configure(yscroll=sc.set)

        self.tree_principal.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        sc.pack(side="right", fill="y", padx=(0, 5), pady=5)

        self.tree_principal.bind("<Button-1>", self._on_item_click_principal)

    # ------------------------------------------------------------------
    # Monitoramento da pasta pedidos/
    # ------------------------------------------------------------------
    def _iniciar_monitoramento_pasta(self):
        self._atualizar_lista_arquivos_locais()
        self.after(3000, self._iniciar_monitoramento_pasta)

    def _atualizar_lista_arquivos_locais(self):
        path_pedidos = Path("pedidos")
        path_pedidos.mkdir(exist_ok=True)

        arquivos = sorted(
            list(path_pedidos.glob("*.html")),
            key=lambda x: x.stat().st_mtime, reverse=True
        )

        novos_dados = [
            (f.stem, datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m/%Y %H:%M"))
            for f in arquivos
        ]

        if novos_dados != self.todos_arquivos_locais:
            self.todos_arquivos_locais = novos_dados
            sel_atual = self.var_radio_arquivo.get() if hasattr(self, 'var_radio_arquivo') else ""
            self.var_radio_arquivo = tk.StringVar(value=sel_atual)
            self._filtrar_lista()

    def _desenhar_lista(self, lista_exibir):
        for w in self.frame_lista_locais.winfo_children():
            w.destroy()

        if not lista_exibir:
            ctk.CTkLabel(self.frame_lista_locais, text="Nenhum HTML", text_color="gray").pack(pady=10)
            return

        for num, dt_str in lista_exibir:
            r = ctk.CTkRadioButton(
                self.frame_lista_locais,
                text=f"Pedido {num}.html\n({dt_str})",
                variable=self.var_radio_arquivo,
                value=num, font=ctk.CTkFont(size=11),
            )
            r.pack(anchor="w", padx=5, pady=4)

        if lista_exibir and not self.var_radio_arquivo.get():
            self.var_radio_arquivo.set(lista_exibir[0][0])

    def _filtrar_lista(self):
        texto = self.var_busca.get().strip().lower()
        if not texto:
            self._desenhar_lista(self.todos_arquivos_locais)
            return
        self._desenhar_lista([(num, dt) for num, dt in self.todos_arquivos_locais if texto in num.lower()])

    # ------------------------------------------------------------------
    # Carregamento do Pedido
    # ------------------------------------------------------------------
    def _abrir_html_selecionado(self):
        num_pedido = self.var_radio_arquivo.get()
        if not num_pedido:
            messagebox.showwarning("Aviso", "Selecione um pedido da lista.")
            return

        try:
            self.pedido_objeto = PreNota(num_pedido)
            if getattr(self.pedido_objeto, "valor_pedido", None) is None:
                self.pedido_objeto.extrai_produtos()

            self.lbl_arquivo_aberto.configure(
                text=f"Arquivo: {num_pedido}.html", text_color="#81c784"
            )

            # Limpar abas parciais antigas se houver
            for nome_aba in list(self.pedidos_parciais.keys()):
                self._fechar_aba_parcial(nome_aba, devolver_itens=False)

            self.contador_parciais = 0
            self.pedidos_parciais.clear()

            self._popular_produtos_iniciais()

        except Exception as e:
            messagebox.showerror("Erro ao Carregar", f"Falha ao ler pedido {num_pedido}: {e}")

    def _popular_produtos_iniciais(self):
        self.produtos_principais.clear()
        self.itens_marcados_principal.clear()

        p = self.pedido_objeto
        num_pedido_stem = self.var_radio_arquivo.get()
        path_html = Path("pedidos") / f"{num_pedido_stem}.html"

        ordem_html_codigos = []
        if path_html.exists():
            try:
                with open(path_html, "r", encoding="utf-8") as f:
                    soup = BeautifulSoup(f.read(), "html.parser")
                for tr in soup.find_all("tr"):
                    texto_tr = tr.get_text()
                    if p and hasattr(p, "produtos") and p.produtos is not None:
                        for _, r in p.produtos.iterrows():
                            cod = str(r.get("Código", "")).strip()
                            if cod and cod in texto_tr and cod not in ordem_html_codigos:
                                ordem_html_codigos.append(cod)
            except Exception:
                pass

        if p and hasattr(p, "produtos") and p.produtos is not None:
            mapa_prods = {}
            for _, r in p.produtos.iterrows():
                cod = str(r.get("Código", "")).strip()
                desc = str(r.get("Descrição", "")).strip()
                qtd = str(r.get("Qtde.", "")).strip()
                try:
                    preco_val = float(r.get("Preço Líq.", 0.0))
                    subtotal_val = float(qtd) * preco_val
                    preco_str = f"R$ {preco_val:,.2f}"
                    subtotal_str = f"R$ {subtotal_val:,.2f}"
                except Exception:
                    preco_val = 0.0
                    subtotal_val = 0.0
                    preco_str = str(r.get("Preço Líq.", "0.00"))
                    subtotal_str = "N/A"

                mapa_prods[cod] = {
                    "codigo": cod,
                    "descricao": desc,
                    "qtde": qtd,
                    "preco_str": preco_str,
                    "subtotal_str": subtotal_str,
                    "preco_val": preco_val,
                    "subtotal_val": subtotal_val
                }

            orig_idx = 0
            for cod in ordem_html_codigos:
                if cod in mapa_prods:
                    item_dict = mapa_prods.pop(cod)
                    item_dict["orig_index"] = orig_idx
                    self.produtos_principais.append(item_dict)
                    orig_idx += 1

            for cod, item_dict in mapa_prods.items():
                item_dict["orig_index"] = orig_idx
                self.produtos_principais.append(item_dict)
                orig_idx += 1

        self._desenhar_tabela_principal(self.produtos_principais)

    def _desenhar_tabela_principal(self, lista_exibir):
        for row in self.tree_principal.get_children():
            self.tree_principal.delete(row)

        for p in lista_exibir:
            cod = p["codigo"]
            marcado = self.itens_marcados_principal.get(cod, False)
            sel_str = "[ X ]" if marcado else "[   ]"

            self.tree_principal.insert(
                "", "end", iid=cod,
                values=(sel_str, cod, p["descricao"], p["qtde"], p["preco_str"], p["subtotal_str"])
            )

    def _filtrar_tabela_principal(self):
        termo = self.var_busca_item_p.get().strip().lower()
        if not termo:
            self._desenhar_tabela_principal(self.produtos_principais)
            return

        filtrados = [
            p for p in self.produtos_principais
            if termo in p["codigo"].lower() or termo in p["descricao"].lower()
        ]
        self._desenhar_tabela_principal(filtrados)

    def _on_item_click_principal(self, event):
        region = self.tree_principal.identify("region", event.x, event.y)
        if region == "cell":
            item_id = self.tree_principal.identify_row(event.y)
            if item_id:
                novo_estado = not self.itens_marcados_principal.get(item_id, False)
                self.itens_marcados_principal[item_id] = novo_estado
                valores = list(self.tree_principal.item(item_id, "values"))
                valores[0] = "[ X ]" if novo_estado else "[   ]"
                self.tree_principal.item(item_id, values=valores)

    def _marcar_todos_principal(self):
        for p in self.produtos_principais:
            self.itens_marcados_principal[p["codigo"]] = True
        self._filtrar_tabela_principal()

    def _desmarcar_todos_principal(self):
        for p in self.produtos_principais:
            self.itens_marcados_principal[p["codigo"]] = False
        self._filtrar_tabela_principal()

    def _ordenar_coluna_principal(self, col):
        estado_atual = self.sort_state_principal.get(col, None)
        for c in ["codigo", "descricao", "qtde", "preco", "subtotal"]:
            if c != col: self.sort_state_principal[c] = None

        novo_estado = "asc" if estado_atual is None else ("desc" if estado_atual == "asc" else None)
        self.sort_state_principal[col] = novo_estado

        if novo_estado is None:
            lista = sorted(self.produtos_principais, key=lambda x: x["orig_index"])
        else:
            rev = (novo_estado == "desc")
            if col == "codigo": lista = sorted(self.produtos_principais, key=lambda x: x["codigo"], reverse=rev)
            elif col == "descricao": lista = sorted(self.produtos_principais, key=lambda x: x["descricao"].lower(), reverse=rev)
            elif col == "qtde": lista = sorted(self.produtos_principais, key=lambda x: float(x["qtde"]) if x["qtde"].isdigit() else 0, reverse=rev)
            elif col == "preco": lista = sorted(self.produtos_principais, key=lambda x: x["preco_val"], reverse=rev)
            elif col == "subtotal": lista = sorted(self.produtos_principais, key=lambda x: x["subtotal_val"], reverse=rev)
            else: lista = self.produtos_principais

        self._desenhar_tabela_principal(lista)

    # ------------------------------------------------------------------
    # GERENCIAMENTO DE PEDIDOS PARCIAIS (NOVAS ABAS)
    # ------------------------------------------------------------------
    def _mover_marcados_para_novo_parcial(self):
        codigos_mover = [cod for cod, marcado in self.itens_marcados_principal.items() if marcado]
        if not codigos_mover:
            messagebox.showinfo("Aviso", "Selecione ao menos um item marcando a caixa 'Mover?'.")
            return

        self.contador_parciais += 1
        nome_aba = f"Pedido Parcial {self.contador_parciais}"

        # Extrair itens da lista principal
        itens_parcial = []
        novos_principais = []
        for p in self.produtos_principais:
            if p["codigo"] in codigos_mover:
                itens_parcial.append(p)
            else:
                novos_principais.append(p)

        self.produtos_principais = novos_principais
        self.itens_marcados_principal.clear()

        # Salvar estado
        self.pedidos_parciais[nome_aba] = {
            "itens": itens_parcial,
            "tab_ref": None,
            "tree_ref": None
        }

        # Criar a nova Aba
        tab_parcial = self.tabview.add(nome_aba)
        self.pedidos_parciais[nome_aba]["tab_ref"] = tab_parcial
        self._montar_layout_aba_parcial(nome_aba, tab_parcial)

        # Atualizar a tabela principal
        self._desenhar_tabela_principal(self.produtos_principais)
        self.tabview.set(nome_aba)

    def _montar_layout_aba_parcial(self, nome_aba, parent_tab):
        frame_top = ctk.CTkFrame(parent_tab, fg_color="transparent")
        frame_top.pack(fill="x", padx=5, pady=5)

        btn_pdf_parcial = ctk.CTkButton(
            frame_top,
            text=f"📄 Gerar PDF ({nome_aba})",
            fg_color="#1f6aa5", hover_color="#144870",
            height=28, font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self._gerar_pdf_de_lista(
                self.pedidos_parciais[nome_aba]["itens"],
                sufixo=nome_aba.replace(" ", "_")
            )
        )
        btn_pdf_parcial.pack(side="left", padx=(0, 10))

        btn_devolver = ctk.CTkButton(
            frame_top,
            text="↩️ Devolver Todos p/ Principal",
            fg_color="#3a3d42", hover_color="#50545b",
            height=28, font=ctk.CTkFont(size=11),
            command=lambda: self._fechar_aba_parcial(nome_aba, devolver_itens=True)
        )
        btn_devolver.pack(side="left")

        # Tabela do Parcial
        colunas = ("codigo", "descricao", "qtde", "preco", "subtotal")
        tree = ttk.Treeview(parent_tab, columns=colunas, show="headings")

        tree.heading("codigo", text="Código")
        tree.heading("descricao", text="Descrição")
        tree.heading("qtde", text="Qtd")
        tree.heading("preco", text="Preço Líq.")
        tree.heading("subtotal", text="Subtotal")

        tree.column("codigo", width=100, anchor="center")
        tree.column("descricao", width=310, anchor="w")
        tree.column("qtde", width=60, anchor="center")
        tree.column("preco", width=95, anchor="e")
        tree.column("subtotal", width=105, anchor="e")

        sc = ttk.Scrollbar(parent_tab, orient="vertical", command=tree.yview)
        tree.configure(yscroll=sc.set)

        tree.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        sc.pack(side="right", fill="y", padx=(0, 5), pady=5)

        self.pedidos_parciais[nome_aba]["tree_ref"] = tree

        # Preencher Tabela
        for p in self.pedidos_parciais[nome_aba]["itens"]:
            tree.insert("", "end", values=(p["codigo"], p["descricao"], p["qtde"], p["preco_str"], p["subtotal_str"]))

    def _fechar_aba_parcial(self, nome_aba, devolver_itens=True):
        if nome_aba not in self.pedidos_parciais:
            return

        if devolver_itens:
            itens_devolver = self.pedidos_parciais[nome_aba]["itens"]
            self.produtos_principais.extend(itens_devolver)
            # Reorganizar pela ordem original
            self.produtos_principais.sort(key=lambda x: x.get("orig_index", 0))
            self._desenhar_tabela_principal(self.produtos_principais)

        self.tabview.delete(nome_aba)
        del self.pedidos_parciais[nome_aba]
        self.tabview.set("Pedido Principal")

    # ------------------------------------------------------------------
    # GERAÇÃO DE PDFS
    # ------------------------------------------------------------------
    def _gerar_pdf_limpo(self):
        """ Gerar PDF do Pedido Principal """
        self._gerar_pdf_de_lista(self.produtos_principais, sufixo="Principal")

    def _gerar_todos_pdfs(self):
        """ Gera o PDF do Pedido Principal e de todas as abas parciais de uma só vez """
        if not self.pedido_objeto:
            messagebox.showwarning("Aviso", "Nenhum pedido aberto.")
            return

        gerados = []
        # PDF Principal
        p_main = self._gerar_pdf_de_lista(self.produtos_principais, sufixo="Principal", silencioso=True)
        if p_main: gerados.append(p_main.name)

        # PDFs Parciais
        for nome_aba, dados in self.pedidos_parciais.items():
            suf = nome_aba.replace(" ", "_")
            p_parc = self._gerar_pdf_de_lista(dados["itens"], sufixo=suf, silencioso=True)
            if p_parc: gerados.append(p_parc.name)

        messagebox.showinfo(
            "Concluído",
            f"Foram gerados {len(gerados)} PDFs na pasta 'pdf_editados/':\n\n" + "\n".join(f"• {g}" for g in gerados)
        )

    def _gerar_pdf_de_lista(self, lista_itens, sufixo="", silencioso=False):
        if not self.pedido_objeto:
            if not silencioso: messagebox.showwarning("Aviso", "Nenhum pedido aberto.")
            return None

        if not lista_itens:
            if not silencioso: messagebox.showwarning("Aviso", "Não há itens para gerar PDF nesta aba.")
            return None

        num_radio_stem = str(self.var_radio_arquivo.get())
        path_html = Path("pedidos") / f"{num_radio_stem}.html"

        num_pedido = num_radio_stem.replace("_editado", "").strip()
        cliente_nome = getattr(self.pedido_objeto, 'cliente_nome', 'CLIENTE')
        data_emissao = datetime.now().strftime('%d/%m/%Y')
        mapa_imagens = {}

        if path_html.exists():
            try:
                with open(path_html, 'r', encoding='utf-8') as f:
                    soup = BeautifulSoup(f.read(), 'html.parser')

                mapa_imagens = self._extrair_mapa_imagens_html(soup)

                elem_info = soup.find(id="informacoes_complementares")
                if elem_info:
                    texto_info = elem_info.get_text()
                    match_num = re.search(r'(?:Número|Pedido|N°|Nº)\s*:?\s*(\d+)', texto_info, re.IGNORECASE)
                    if match_num:
                        num_pedido = match_num.group(1).strip()

                elem_cliente = soup.find(id="selecionado_autocomplete_id_codigo_cliente")
                if elem_cliente:
                    small_tag = elem_cliente.find('small')
                    if small_tag and small_tag.get_text().strip():
                        cliente_nome = small_tag.get_text().strip()
            except Exception:
                pass

        dir_pdf = Path("pdf_editados")
        dir_pdf.mkdir(exist_ok=True)
        nome_arquivo_pdf = f"Pedido_{num_pedido}_{sufixo}_limpo.pdf" if sufixo else f"Pedido_{num_pedido}_limpo.pdf"
        path_pdf = dir_pdf / nome_arquivo_pdf

        try:
            doc = SimpleDocTemplate(
                str(path_pdf), pagesize=A4, rightMargin=25, leftMargin=25, topMargin=25, bottomMargin=25
            )
            styles = getSampleStyleSheet()

            style_title = ParagraphStyle(
                'DocTitle', parent=styles['Heading1'], fontSize=15, leading=18,
                textColor=colors.HexColor('#002b49'), fontName='Helvetica-Bold'
            )
            style_sub = ParagraphStyle(
                'DocSub', parent=styles['Normal'], fontSize=10.5, leading=14,
                textColor=colors.HexColor('#222222'), fontName='Helvetica'
            )
            style_th = ParagraphStyle(
                'TableHead', parent=styles['Normal'], fontSize=9, leading=11,
                textColor=colors.HexColor('#111111'), fontName='Helvetica-Bold'
            )
            style_td = ParagraphStyle(
                'TableData', parent=styles['Normal'], fontSize=8.5, leading=11,
                textColor=colors.HexColor('#222222'), fontName='Helvetica'
            )
            style_td_center = ParagraphStyle('TableDataCenter', parent=style_td, alignment=1)

            elements = []
            titulo_txt = f"Pedido N° {num_pedido} ({sufixo.replace('_', ' ')})" if sufixo else f"Pedido N° {num_pedido}"
            elements.append(Paragraph(f"<b>{titulo_txt}</b>", style_title))
            elements.append(Spacer(1, 5))

            info_cabecalho = f"<b>Cliente:</b> {cliente_nome}<br/><b>Data de Emissão:</b> {data_emissao}"
            elements.append(Paragraph(info_cabecalho, style_sub))
            elements.append(Spacer(1, 8))
            elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#cccccc'), spaceAfter=10))

            data_tabela = [
                [
                    Paragraph("#", style_th),
                    Paragraph("Foto", style_th),
                    Paragraph("Código", style_th),
                    Paragraph("Descrição do Produto", style_th),
                    Paragraph("Qtde.", ParagraphStyle('ThCenter', parent=style_th, alignment=1))
                ]
            ]

            total_qtd = 0
            for idx, item in enumerate(lista_itens, start=1):
                try: total_qtd += float(item['qtde'])
                except Exception: total_qtd += 1

                cell_foto = Paragraph("-", style_td_center)
                img_url = mapa_imagens.get(item['codigo'])
                if img_url:
                    try:
                        req = urllib.request.urlopen(img_url, timeout=2.5)
                        pil_img = PILImage.open(io.BytesIO(req.read()))
                        pil_img.thumbnail((38, 38))
                        img_buf = io.BytesIO()
                        pil_img.save(img_buf, format='PNG')
                        img_buf.seek(0)
                        cell_foto = RLImage(img_buf, width=35, height=35)
                    except Exception:
                        pass

                data_tabela.append([
                    Paragraph(str(idx), style_td_center),
                    cell_foto,
                    Paragraph(item['codigo'], style_td),
                    Paragraph(item['descricao'], style_td),
                    Paragraph(str(item['qtde']), style_td_center)
                ])

            tabela = Table(data_tabela, colWidths=[30, 50, 110, 290, 60], repeatRows=1)
            tabela.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f0f0f0')),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
            ]))

            elements.append(tabela)
            elements.append(Spacer(1, 12))

            resumo_html = f"<b>Quantidade Total de Itens:</b> {int(total_qtd)}"
            elements.append(KeepTogether([
                HRFlowable(width="100%", thickness=1, color=colors.HexColor('#cccccc'), spaceAfter=6),
                Paragraph(resumo_html, ParagraphStyle('Resumo', parent=style_sub, fontSize=11, leading=15)),
            ]))

            doc.build(elements)

            if not silencioso:
                messagebox.showinfo("Sucesso", f"PDF gerado com sucesso!\n\nSalvo em: {path_pdf}")
            return path_pdf

        except Exception as e:
            if not silencioso: messagebox.showerror("Erro ao Gerar PDF", str(e))
            return None

    def _extrair_mapa_imagens_html(self, soup):
        mapa_imgs = {}
        try:
            for tr in soup.find_all('tr'):
                img_tag = tr.find('img')
                if img_tag and img_tag.get('src'):
                    src = img_tag['src']
                    if 'sem_imagem' not in src and 'carregando' not in src and not src.endswith('.svg'):
                        for td in tr.find_all('td'):
                            txt = td.get_text().strip()
                            if txt and len(txt) > 2 and not txt.startswith('R$'):
                                mapa_imgs[txt] = src
        except Exception:
            pass
        return mapa_imgs

    # ------------------------------------------------------------------
    # SALVAR HTML EDITADO
    # ------------------------------------------------------------------
    def _salvar_novo_html(self):
        """ Grava um arquivo HTML contendo apenas os itens que ficaram no Pedido Principal """
        if not self.pedido_objeto:
            messagebox.showwarning("Aviso", "Nenhum pedido está aberto.")
            return

        codigos_manter = [p["codigo"] for p in self.produtos_principais]

        num_radio_stem = str(self.var_radio_arquivo.get())
        path_html = Path("pedidos") / f"{num_radio_stem}.html"
        if not path_html.exists():
            messagebox.showerror("Erro", f"Arquivo {path_html} não foi encontrado.")
            return

        try:
            with open(path_html, "r", encoding="utf-8") as f:
                soup = BeautifulSoup(f.read(), "html.parser")

            # Remove do HTML qualquer item que foi movido para um pedido parcial
            for tr in soup.find_all("tr"):
                texto_tr = tr.get_text()
                # Verifica se a tr contém código de produto que NÃO está mais no principal
                for p_orig in self.pedido_objeto.produtos.itertuples():
                    cod = str(getattr(p_orig, 'Código', '')).strip()
                    if cod and cod in texto_tr and cod not in codigos_manter:
                        tr.decompose()
                        break

            path_salvar = Path("pedidos") / f"{num_radio_stem}_editado.html"
            with open(path_salvar, "w", encoding="utf-8") as f:
                f.write(str(soup))

            messagebox.showinfo("Sucesso", f"Novo HTML salvo!\n\nArquivo: {path_salvar.name}")
            self._atualizar_lista_arquivos_locais()

        except Exception as e:
            messagebox.showerror("Erro ao Salvar", str(e))


if __name__ == "__main__":
    app = EditorHtmlPedidosApp()
    app.mainloop()