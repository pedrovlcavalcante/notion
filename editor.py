from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from bs4 import BeautifulSoup
import customtkinter as ctk
import urllib.request
import io
import re

# Importa a classe PreNota do seu projeto que faz o parse dos dados
from pre_notacp import PreNota

# ReportLab para geração direta de PDF profissional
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

        self.title("Editor e Gerador de PDF de Pedidos")
        self.geometry("1100x750")
        self.minsize(950, 650)

        self.pedido_objeto = None
        self.itens_remocao_estado = {}  # {codigo: True/False}
        self.todos_arquivos_locais = []

        # Estrutura para controle de ordenação e filtro dos itens
        self.produtos_carregados = []  # Lista de dicts mantendo a ordem original do HTML
        self.sort_state = {}  # Estado de ordenação por coluna: None -> 'asc' -> 'desc' -> None

        self._criar_layout()
        self._atualizar_lista_arquivos_locais()

        # AJUSTE 2: Auto-refresh contínuo da lista de arquivos HTML a cada 3000ms (3 segundos)
        self._iniciar_monitoramento_pasta()

    def _criar_layout(self):
        # Cabeçalho da Aplicação
        self.header_frame = ctk.CTkFrame(self, corner_radius=0)
        self.header_frame.pack(fill="x", padx=0, pady=0)

        self.lbl_titulo = ctk.CTkLabel(
            self.header_frame,
            text="EDITOR E GERADOR DE PDF DE PEDIDOS",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self.lbl_titulo.pack(pady=12)

        # Container Principal
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True, padx=15, pady=10)

        # ------------------------------------------------------------------
        # Lado Esquerdo: Lista de Arquivos HTML Locais
        # ------------------------------------------------------------------
        self.left_frame = ctk.CTkFrame(self.main_container, width=380)
        self.left_frame.pack(side="left", fill="both", padx=(0, 10), pady=0)

        ctk.CTkLabel(
            self.left_frame,
            text="1. Localizar / Filtrar Pedido",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(12, 4))

        self.var_busca = tk.StringVar()
        self.var_busca.trace_add("write", lambda *args: self._filtrar_lista())
        self.entry_busca = ctk.CTkEntry(
            self.left_frame,
            textvariable=self.var_busca,
            placeholder_text="Digite o número (ex: 16885)",
        )
        self.entry_busca.pack(fill="x", padx=15, pady=(0, 8))

        # Cabeçalho da lista com botão de atualização manual rápida
        frame_head_lista = ctk.CTkFrame(self.left_frame, fg_color="transparent")
        frame_head_lista.pack(fill="x", padx=15, pady=(4, 4))

        ctk.CTkLabel(
            frame_head_lista,
            text="Arquivos Encontrados (pedidos/)",
            font=ctk.CTkFont(size=13, weight="bold"),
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
        self.frame_lista_locais.pack(
            fill="both", expand=True, padx=15, pady=(0, 10)
        )

        self.btn_abrir_selecionado = ctk.CTkButton(
            self.left_frame,
            text="📂 Abrir e Carregar Itens",
            height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._abrir_html_selecionado,
        )
        self.btn_abrir_selecionado.pack(fill="x", padx=15, pady=(0, 15))

        # ------------------------------------------------------------------
        # Lado Direito: Tabela de Itens para Exclusão e Ações de Exportação
        # ------------------------------------------------------------------
        self.right_frame = ctk.CTkFrame(self.main_container)
        self.right_frame.pack(side="right", fill="both", expand=True)

        # Topo da Tabela
        self.frame_topo_tabela = ctk.CTkFrame(
            self.right_frame, fg_color="transparent"
        )
        self.frame_topo_tabela.pack(fill="x", padx=15, pady=(12, 6))

        self.lbl_arquivo_aberto = ctk.CTkLabel(
            self.frame_topo_tabela,
            text="Nenhum arquivo aberto",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="gray",
        )
        self.lbl_arquivo_aberto.pack(side="left")

        # Container para os botões de ação
        self.frame_botoes_acao = ctk.CTkFrame(
            self.frame_topo_tabela, fg_color="transparent"
        )
        self.frame_botoes_acao.pack(side="right")

        self.btn_gerar_pdf = ctk.CTkButton(
            self.frame_botoes_acao,
            text="📄 Gerar PDF Limpo",
            fg_color="#1f6aa5",
            hover_color="#144870",
            height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._gerar_pdf_limpo,
        )
        self.btn_gerar_pdf.pack(side="right", padx=(5, 0))

        self.btn_salvar_html = ctk.CTkButton(
            self.frame_botoes_acao,
            text="💾 Salvar HTML",
            fg_color="#2b8a3e",
            hover_color="#1e632c",
            height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._salvar_novo_html,
        )
        self.btn_salvar_html.pack(side="right")

        # Linha de Seleção Rápida e Busca por Código do Item
        self.frame_botoes_selecao = ctk.CTkFrame(
            self.right_frame, fg_color="transparent"
        )
        self.frame_botoes_selecao.pack(fill="x", padx=15, pady=(0, 6))

        btn_marcar = ctk.CTkButton(
            self.frame_botoes_selecao,
            text="Marcar Todos para Exclusão",
            width=160,
            height=26,
            fg_color="#3a3d42",
            hover_color="#50545b",
            font=ctk.CTkFont(size=11),
            command=self._marcar_todos,
        )
        btn_marcar.pack(side="left", padx=(0, 5))

        btn_desmarcar = ctk.CTkButton(
            self.frame_botoes_selecao,
            text="Desmarcar Todos",
            width=120,
            height=26,
            fg_color="#3a3d42",
            hover_color="#50545b",
            font=ctk.CTkFont(size=11),
            command=self._desmarcar_todos,
        )
        btn_desmarcar.pack(side="left")

        # Barra de Busca para os Itens do Pedido (por código)
        self.var_busca_item = tk.StringVar()
        self.var_busca_item.trace_add("write", lambda *args: self._filtrar_tabela_itens())
        self.entry_busca_item = ctk.CTkEntry(
            self.frame_botoes_selecao,
            textvariable=self.var_busca_item,
            placeholder_text="🔍 Buscar item por código...",
            width=200,
            height=26,
            font=ctk.CTkFont(size=11)
        )
        self.entry_busca_item.pack(side="right")

        # Tabela (Treeview)
        style = ttk.Style()
        style.theme_use("default")
        style.configure(
            "Treeview",
            background="#2a2d32",
            foreground="white",
            rowheight=26,
            fieldbackground="#2a2d32",
        )
        style.map("Treeview", background=[("selected", "#1f6aa5")])
        style.configure(
            "Treeview.Heading",
            background="#1f1f1f",
            foreground="white",
            font=("Arial", 10, "bold"),
        )

        colunas = ("sel", "codigo", "descricao", "qtde", "preco", "subtotal")
        self.tree_itens = ttk.Treeview(
            self.right_frame, columns=colunas, show="headings"
        )

        # Cabeçalhos com ordenação (Ascendente, Descendente e Original)
        self.tree_itens.heading("sel", text="Excluir?")
        self.tree_itens.heading("codigo", text="Código", command=lambda: self._ordenar_coluna("codigo"))
        self.tree_itens.heading("descricao", text="Descrição", command=lambda: self._ordenar_coluna("descricao"))
        self.tree_itens.heading("qtde", text="Qtd", command=lambda: self._ordenar_coluna("qtde"))
        self.tree_itens.heading("preco", text="Preço Líq.", command=lambda: self._ordenar_coluna("preco"))
        self.tree_itens.heading("subtotal", text="Subtotal", command=lambda: self._ordenar_coluna("subtotal"))

        self.tree_itens.column("sel", width=70, anchor="center")
        self.tree_itens.column("codigo", width=110, anchor="center")
        self.tree_itens.column("descricao", width=290, anchor="w")
        self.tree_itens.column("qtde", width=50, anchor="center")
        self.tree_itens.column("preco", width=90, anchor="e")
        self.tree_itens.column("subtotal", width=100, anchor="e")

        scrollbar = ttk.Scrollbar(
            self.right_frame, orient="vertical", command=self.tree_itens.yview
        )
        self.tree_itens.configure(yscroll=scrollbar.set)

        self.tree_itens.pack(
            side="left", fill="both", expand=True, padx=(15, 0), pady=(0, 15)
        )
        scrollbar.pack(side="right", fill="y", padx=(0, 15), pady=(0, 15))

        self.tree_itens.bind("<Button-1>", self._on_item_click)

    # ------------------------------------------------------------------
    # Lista de Arquivos Locais e Monitoramento Automático
    # ------------------------------------------------------------------
    def _iniciar_monitoramento_pasta(self):
        """ Revisa a pasta pedidos/ periodicamente sem travar a interface """
        self._atualizar_lista_arquivos_locais()
        self.after(3000, self._iniciar_monitoramento_pasta)

    def _atualizar_lista_arquivos_locais(self):
        path_pedidos = Path("pedidos")
        path_pedidos.mkdir(exist_ok=True)

        arquivos = sorted(
            list(path_pedidos.glob("*.html")),
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )

        novos_dados = []
        for f in arquivos:
            dt_str = datetime.fromtimestamp(f.stat().st_mtime).strftime(
                "%d/%m/%Y %H:%M"
            )
            novos_dados.append((f.stem, dt_str))

        # Atualizar apenas se houver diferença de arquivos na pasta
        if novos_dados != self.todos_arquivos_locais:
            self.todos_arquivos_locais = novos_dados
            
            # Preservar a seleção atual se ela ainda existir
            selecionado_atual = self.var_radio_arquivo.get() if hasattr(self, 'var_radio_arquivo') else ""
            self.var_radio_arquivo = tk.StringVar(value=selecionado_atual)
            
            self._filtrar_lista()

    def _desenhar_lista(self, lista_exibir):
        for w in self.frame_lista_locais.winfo_children():
            w.destroy()

        if not lista_exibir:
            ctk.CTkLabel(
                self.frame_lista_locais,
                text="Nenhum HTML encontrado",
                text_color="gray",
            ).pack(pady=10)
            return

        for num, dt_str in lista_exibir:
            r = ctk.CTkRadioButton(
                self.frame_lista_locais,
                text=f"Pedido {num}.html\n({dt_str})",
                variable=self.var_radio_arquivo,
                value=num,
                font=ctk.CTkFont(size=11),
            )
            r.pack(anchor="w", padx=5, pady=4)

        if lista_exibir and not self.var_radio_arquivo.get():
            self.var_radio_arquivo.set(lista_exibir[0][0])

    def _filtrar_lista(self):
        texto = self.var_busca.get().strip().lower()
        if not texto:
            self._desenhar_lista(self.todos_arquivos_locais)
            return

        filtrados = [
            (num, dt)
            for num, dt in self.todos_arquivos_locais
            if texto in num.lower()
        ]
        self._desenhar_lista(filtrados)

    # ------------------------------------------------------------------
    # Leitura usando a Classe PreNota e BeautifulSoup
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

            self._popular_tabela_itens()

        except Exception as e:
            messagebox.showerror(
                "Erro ao Carregar", f"Falha ao ler pedido {num_pedido}: {e}"
            )

    def _popular_tabela_itens(self):
        self.produtos_carregados.clear()
        self.itens_remocao_estado.clear()
        self.sort_state.clear()
        self._restaurar_titulos_cabecalhos()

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
                    self.produtos_carregados.append(item_dict)
                    orig_idx += 1

            for cod, item_dict in mapa_prods.items():
                item_dict["orig_index"] = orig_idx
                self.produtos_carregados.append(item_dict)
                orig_idx += 1

        self._desenhar_tabela_itens(self.produtos_carregados)

    def _desenhar_tabela_itens(self, lista_exibir):
        for row in self.tree_itens.get_children():
            self.tree_itens.delete(row)

        for p in lista_exibir:
            cod = p["codigo"]
            marcado = self.itens_remocao_estado.get(cod, False)
            sel_str = "[ X ]" if marcado else "[   ]"

            self.tree_itens.insert(
                "",
                "end",
                iid=cod,
                values=(sel_str, cod, p["descricao"], p["qtde"], p["preco_str"], p["subtotal_str"]),
            )

    def _filtrar_tabela_itens(self):
        termo = self.var_busca_item.get().strip().lower()
        if not termo:
            self._desenhar_tabela_itens(self.produtos_carregados)
            return

        filtrados = [
            p for p in self.produtos_carregados
            if termo in p["codigo"].lower() or termo in p["descricao"].lower()
        ]
        self._desenhar_tabela_itens(filtrados)

    def _ordenar_coluna(self, col):
        estado_atual = self.sort_state.get(col, None)
        
        for c in ["codigo", "descricao", "qtde", "preco", "subtotal"]:
            if c != col:
                self.sort_state[c] = None

        if estado_atual is None:
            novo_estado = "asc"
        elif estado_atual == "asc":
            novo_estado = "desc"
        else:
            novo_estado = None

        self.sort_state[col] = novo_estado
        self._atualizar_titulos_cabecalho(col, novo_estado)

        if novo_estado is None:
            lista_ordenada = sorted(self.produtos_carregados, key=lambda x: x["orig_index"])
        else:
            reverse = (novo_estado == "desc")
            if col == "codigo":
                lista_ordenada = sorted(self.produtos_carregados, key=lambda x: x["codigo"], reverse=reverse)
            elif col == "descricao":
                lista_ordenada = sorted(self.produtos_carregados, key=lambda x: x["descricao"].lower(), reverse=reverse)
            elif col == "qtde":
                def parse_qtd(x):
                    try:
                        return float(x["qtde"])
                    except Exception:
                        return 0.0
                lista_ordenada = sorted(self.produtos_carregados, key=parse_qtd, reverse=reverse)
            elif col == "preco":
                lista_ordenada = sorted(self.produtos_carregados, key=lambda x: x["preco_val"], reverse=reverse)
            elif col == "subtotal":
                lista_ordenada = sorted(self.produtos_carregados, key=lambda x: x["subtotal_val"], reverse=reverse)
            else:
                lista_ordenada = self.produtos_carregados

        self._desenhar_tabela_itens(lista_ordenada)

    def _atualizar_titulos_cabecalho(self, col_ativa, estado):
        titulos_base = {
            "codigo": "Código",
            "descricao": "Descrição",
            "qtde": "Qtd",
            "preco": "Preço Líq.",
            "subtotal": "Subtotal"
        }
        for col, titulo in titulos_base.items():
            if col == col_ativa and estado:
                sufixo = " ▲" if estado == "asc" else " ▼"
                self.tree_itens.heading(col, text=titulo + sufixo)
            else:
                self.tree_itens.heading(col, text=titulo)

    def _restaurar_titulos_cabecalhos(self):
        self._atualizar_titulos_cabecalho("", None)

    # ------------------------------------------------------------------
    # Eventos de Clique
    # ------------------------------------------------------------------
    def _on_item_click(self, event):
        region = self.tree_itens.identify("region", event.x, event.y)
        if region == "cell":
            item_id = self.tree_itens.identify_row(event.y)
            if item_id:
                novo_estado = not self.itens_remocao_estado.get(item_id, False)
                self.itens_remocao_estado[item_id] = novo_estado

                valores = list(self.tree_itens.item(item_id, "values"))
                valores[0] = "[ X ]" if novo_estado else "[   ]"
                self.tree_itens.item(item_id, values=valores)

    def _marcar_todos(self):
        for p in self.produtos_carregados:
            cod = p["codigo"]
            self.itens_remocao_estado[cod] = True
        self._filtrar_tabela_itens()

    def _desmarcar_todos(self):
        for p in self.produtos_carregados:
            cod = p["codigo"]
            self.itens_remocao_estado[cod] = False
        self._filtrar_tabela_itens()

    def _extrair_mapa_imagens_html(self, soup):
        mapa_imgs = {}
        try:
            for tr in soup.find_all('tr'):
                img_tag = tr.find('img')
                if img_tag and img_tag.get('src'):
                    src = img_tag['src']
                    if 'sem_imagem' not in src and 'carregando' not in src and not src.endswith('.svg'):
                        tds = tr.find_all('td')
                        for td in tds:
                            txt = td.get_text().strip()
                            if txt and len(txt) > 2 and not txt.startswith('R$'):
                                mapa_imgs[txt] = src
        except Exception:
            pass
        return mapa_imgs

    # ------------------------------------------------------------------
    # GERAÇÃO DO PDF LIMPO
    # AJUSTE 1: Salvar na pasta dedicada "pdf_editados/"
    # ------------------------------------------------------------------
    def _gerar_pdf_limpo(self):
        if not self.pedido_objeto:
            messagebox.showwarning("Aviso", "Nenhum pedido está aberto.")
            return

        itens_manter = []
        for p in self.produtos_carregados:
            cod = p["codigo"]
            if not self.itens_remocao_estado.get(cod, False):
                itens_manter.append({
                    "codigo": cod,
                    "descricao": p["descricao"],
                    "qtde": p["qtde"]
                })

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

                # Extração do Número do Pedido via XPath //*[@id="informacoes_complementares"]/div/div/div[1]/div[1]/div/div[2]
                elem_info = soup.find(id="informacoes_complementares")
                if elem_info:
                    texto_info = elem_info.get_text()
                    match_num = re.search(r'(?:Número|Pedido|N°|Nº)\s*:?\s*(\d+)', texto_info, re.IGNORECASE)
                    if match_num:
                        num_pedido = match_num.group(1).strip()
                    else:
                        divs = elem_info.find_all('div')
                        for d in divs:
                            txt_d = d.get_text().strip()
                            if txt_d.isdigit() and len(txt_d) >= 3:
                                num_pedido = txt_d
                                break

                # Extração do Nome do Cliente pelo XPath //*[@id="selecionado_autocomplete_id_codigo_cliente"]/span/div/div[1]/div[1]/h5/small[1]
                elem_cliente = soup.find(id="selecionado_autocomplete_id_codigo_cliente")
                if elem_cliente:
                    small_tag = elem_cliente.find('small')
                    if small_tag and small_tag.get_text().strip():
                        cliente_nome = small_tag.get_text().strip()
                    else:
                        txt_c = elem_cliente.get_text().strip()
                        if txt_c:
                            cliente_nome = txt_c.split('\n')[0].strip()

                # Extração da Data de Emissão pelo XPath //*[@id="informacoes_complementares"]/div/div/div[1]/div[2]/div/div[2]
                if elem_info:
                    for line in elem_info.get_text().splitlines():
                        line_clean = line.strip()
                        if '/' in line_clean and len(line_clean) >= 10:
                            match_dt = re.search(r'\b\d{2}/\d{2}/\d{4}\b', line_clean)
                            if match_dt:
                                data_emissao = match_dt.group(0)
                                break
            except Exception as e:
                print(f"Aviso ao ler HTML: {e}")

        # AJUSTE 1: Criar pasta 'pdf_editados' e salvar o arquivo PDF limpo nela
        dir_pdf = Path("pdf_editados")
        dir_pdf.mkdir(exist_ok=True)
        path_pdf = dir_pdf / f"Pedido_{num_pedido}_limpo.pdf"

        try:
            doc = SimpleDocTemplate(
                str(path_pdf),
                pagesize=A4,
                rightMargin=25,
                leftMargin=25,
                topMargin=25,
                bottomMargin=25
            )

            styles = getSampleStyleSheet()

            style_title = ParagraphStyle(
                'DocTitle',
                parent=styles['Heading1'],
                fontSize=16,
                leading=18,
                textColor=colors.HexColor('#002b49'),
                fontName='Helvetica-Bold'
            )

            style_sub = ParagraphStyle(
                'DocSub',
                parent=styles['Normal'],
                fontSize=11,
                leading=15,
                textColor=colors.HexColor('#222222'),
                fontName='Helvetica'
            )

            style_th = ParagraphStyle(
                'TableHead',
                parent=styles['Normal'],
                fontSize=9,
                leading=11,
                textColor=colors.HexColor('#111111'),
                fontName='Helvetica-Bold'
            )

            style_td = ParagraphStyle(
                'TableData',
                parent=styles['Normal'],
                fontSize=8.5,
                leading=11,
                textColor=colors.HexColor('#222222'),
                fontName='Helvetica'
            )

            style_td_center = ParagraphStyle(
                'TableDataCenter',
                parent=style_td,
                alignment=1
            )

            elements = []

            # Cabeçalho Limpo
            elements.append(Paragraph(f"<b>Pedido N° {num_pedido}</b>", style_title))
            elements.append(Spacer(1, 6))

            info_cabecalho = f"""
            <b>Cliente:</b> {cliente_nome}<br/>
            <b>Data de Emissão:</b> {data_emissao}
            """
            elements.append(Paragraph(info_cabecalho, style_sub))
            elements.append(Spacer(1, 8))
            elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#cccccc'), spaceAfter=12))

            # Tabela de Produtos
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

            for idx, item in enumerate(itens_manter, start=1):
                try:
                    q_val = float(item['qtde'])
                    total_qtd += q_val
                except Exception:
                    q_val = 1

                cell_foto = Paragraph("-", style_td_center)
                img_url = mapa_imagens.get(item['codigo'])
                if img_url:
                    try:
                        req = urllib.request.urlopen(img_url, timeout=3)
                        img_data = req.read()
                        pil_img = PILImage.open(io.BytesIO(img_data))
                        pil_img.thumbnail((38, 38))
                        img_buf = io.BytesIO()
                        pil_img.save(img_buf, format='PNG')
                        img_buf.seek(0)
                        cell_foto = RLImage(img_buf, width=35, height=35)
                    except Exception:
                        cell_foto = Paragraph("-", style_td_center)

                data_tabela.append([
                    Paragraph(str(idx), style_td_center),
                    cell_foto,
                    Paragraph(item['codigo'], style_td),
                    Paragraph(item['descricao'], style_td),
                    Paragraph(str(item['qtde']), style_td_center)
                ])

            col_widths = [30, 50, 110, 290, 60]

            tabela = Table(data_tabela, colWidths=col_widths, repeatRows=1)
            tabela.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f0f0f0')),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
                ('TOPPADDING', (0, 0), (-1, -1), 5),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
            ]))

            elements.append(tabela)
            elements.append(Spacer(1, 15))

            # Rodapé com Quantidade Total
            resumo_html = f"<b>Quantidade Total de Itens:</b> {int(total_qtd)}"
            elements.append(KeepTogether([
                HRFlowable(width="100%", thickness=1, color=colors.HexColor('#cccccc'), spaceAfter=8),
                Paragraph(resumo_html, ParagraphStyle('Resumo', parent=style_sub, fontSize=11, leading=15)),
            ]))

            doc.build(elements)

            messagebox.showinfo(
                "PDF Gerado com Sucesso",
                f"O arquivo PDF limpo foi gerado com sucesso!\n\nSalvo em: {path_pdf}"
            )

        except Exception as e:
            messagebox.showerror("Erro ao Gerar PDF", f"Falha na criação do PDF: {e}")

    def _salvar_novo_html(self):
        if not self.pedido_objeto:
            messagebox.showwarning("Aviso", "Nenhum pedido está aberto.")
            return

        codigos_excluir = []
        for p in self.produtos_carregados:
            cod = p["codigo"]
            if self.itens_remocao_estado.get(cod, False):
                codigos_excluir.append(cod)

        if not codigos_excluir:
            messagebox.showinfo(
                "Aviso", "Nenhum item foi marcado para exclusão."
            )
            return

        num_radio_stem = str(self.var_radio_arquivo.get())
        path_html = Path("pedidos") / f"{num_radio_stem}.html"
        if not path_html.exists():
            messagebox.showerror(
                "Erro", f"Arquivo {path_html} não foi encontrado."
            )
            return

        try:
            with open(path_html, "r", encoding="utf-8") as f:
                soup = BeautifulSoup(f.read(), "html.parser")

            removidos_count = 0
            for tr in soup.find_all("tr"):
                texto_tr = tr.get_text()
                for cod in codigos_excluir:
                    if cod in texto_tr:
                        tr.decompose()
                        removidos_count += 1
                        break

            path_salvar = Path("pedidos") / f"{num_radio_stem}_editado.html"
            with open(path_salvar, "w", encoding="utf-8") as f:
                f.write(str(soup))

            messagebox.showinfo(
                "Sucesso",
                f"Novo HTML gerado com sucesso!\n\nArquivo: {path_salvar.name}",
            )

            self._atualizar_lista_arquivos_locais()
            self.var_radio_arquivo.set(path_salvar.stem)
            self._abrir_html_selecionado()

        except Exception as e:
            messagebox.showerror("Erro ao Salvar", str(e))


if __name__ == "__main__":
    app = EditorHtmlPedidosApp()
    app.mainloop()