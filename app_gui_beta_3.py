import csv
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk
import customtkinter as ctk

# Importa a classe PreNota do seu arquivo
from pre_notacp import PreNota

# Configuração visual do CustomTkinter
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

logging.basicConfig(
    filename="historico_pedidos.log",
    level=logging.INFO,
    format="%(asctime)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    encoding="utf-8",
)


class TextRedirector:
    """Classe para redirecionar prints do terminal diretamente para o Log de Execução da GUI."""

    def __init__(self, log_callback):
        self.log_callback = log_callback

    def write(self, str_val):
        str_val = str_val.strip()
        if str_val:
            self.log_callback(f"[CONSOLE] {str_val}")

    def flush(self):
        pass


class SistemaPreNotasApp(ctk.CTk):

    def __init__(self):
        super().__init__()

        self._timer_busca = None
        self.selecionados_locais = set()

        self.title("Sistema de Pré-Notas 2.0")
        self.geometry("1150x920")
        self.minsize(1050, 820)

        # Controle de múltiplos pedidos e status
        self.pedidos_carregados = {}  # {numero: objeto_PreNota}
        self.status_pedidos = {}  # {numero: "✅" ou "⏳"}
        self.lista_numeros = []
        self.indice_atual = 0

        # Mapeamento {numero: (var_bool, data_hora_str)}
        self.dict_checkboxes_locais = {}
        self.todos_arquivos_locais = []  # List de tuplas: [(num, data_hora_str), ...]

        # Flag para evitar loops no recálculo em tempo real durante a troca de pedido
        self._carregando_ui = False

        # Carrega dados locais
        self.dict_transportadoras = self._carregar_dict_transportadoras()
        self.lista_transportadoras = ["--------"] + list(
            self.dict_transportadoras.keys()
        )

        self._criar_layout()

        # Redireciona o stdout e stderr para o log da GUI
        sys.stdout = TextRedirector(self._log)
        sys.stderr = TextRedirector(self._log)

        # Atualiza a lista de arquivos da pasta local
        self._atualizar_lista_arquivos_locais()

    def pedir_input_gui(self, titulo, mensagem):
        """Abre uma caixa de diálogo em thread-safe pedindo entrada do usuário."""
        resultado = {"val": None}
        evento = threading.Event()

        def _abrir_dialogo():
            dialog = ctk.CTkInputDialog(text=mensagem, title=titulo)
            val = dialog.get_input()
            resultado["val"] = val if val is not None else ""
            evento.set()

        self.after(0, _abrir_dialogo)
        evento.wait()
        return resultado["val"]

    def _carregar_dict_transportadoras(self):
        try:
            with open("transportadoras.json", "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Erro ao carregar transportadoras.json: {e}")
            return {}

    def _criar_layout(self):
        # Cabeçalho
        self.header_frame = ctk.CTkFrame(self, corner_radius=0)
        self.header_frame.pack(fill="x", padx=0, pady=0)

        self.lbl_titulo = ctk.CTkLabel(
            self.header_frame,
            text="SISTEMA DE PRÉ-NOTAS 2.0",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        self.lbl_titulo.pack(pady=12)

        # Container Principal
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True, padx=15, pady=10)

        # ------------------------------------------------------------------
        # Lado Esquerdo: Formulário, Seleção e Entradas
        # ------------------------------------------------------------------
        self.left_frame = ctk.CTkFrame(self.main_container, width=460)
        self.left_frame.pack(side="left", fill="both", padx=(0, 10), pady=0)

        # 1. Pesquisa & Download
        ctk.CTkLabel(
            self.left_frame,
            text="1. Localizar / Baixar Pedido(s)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(8, 4))

        self.search_frame = ctk.CTkFrame(
            self.left_frame, fg_color="transparent"
        )
        self.search_frame.pack(fill="x", padx=15, pady=2)

        self.var_busca = tk.StringVar()
        self.var_busca.trace_add("write", lambda *args: self._agendar_filtro_locais())
        self.entry_numero_pedido = ctk.CTkEntry(
            self.search_frame,
            textvariable=self.var_busca,
            placeholder_text="Digite para buscar local ou baixar (ex: 17039)",
        )
        self.entry_numero_pedido.pack(
            side="left", fill="x", expand=True, padx=(0, 5)
        )

        self.btn_buscar = ctk.CTkButton(
            self.search_frame,
            text="Baixar Mercus",
            width=100,
            command=self._baixar_pedidos_mercus_async,
        )
        self.btn_buscar.pack(side="right")

        # 2. Lista de Pedidos Locais
        ctk.CTkLabel(
            self.left_frame,
            text="2. Pedidos Encontrados na Pasta Local",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(10, 4))

        # Painel Rolável de Checkboxes
        self.frame_lista_locais = ctk.CTkScrollableFrame(
            self.left_frame, height=125
        )
        self.frame_lista_locais.pack(fill="x", padx=15, pady=(0, 4))

        # Ações da Seleção
        self.frame_acoes_selecao = ctk.CTkFrame(
            self.left_frame, fg_color="transparent"
        )
        self.frame_acoes_selecao.pack(fill="x", padx=15, pady=(0, 8))

        btn_marcar_todos = ctk.CTkButton(
            self.frame_acoes_selecao,
            text="Marcar Todos",
            width=90,
            height=24,
            fg_color="#3a3d42",
            hover_color="#50545b",
            font=ctk.CTkFont(size=11),
            command=self._marcar_todos_locais,
        )
        btn_marcar_todos.pack(side="left", padx=(0, 5))

        btn_desmarcar_todos = ctk.CTkButton(
            self.frame_acoes_selecao,
            text="Desmarcar",
            width=80,
            height=24,
            fg_color="#3a3d42",
            hover_color="#50545b",
            font=ctk.CTkFont(size=11),
            command=self._desmarcar_todos_locais,
        )
        btn_desmarcar_todos.pack(side="left", padx=5)

        btn_carregar_sel = ctk.CTkButton(
            self.frame_acoes_selecao,
            text="📥 Carregar Selecionados",
            height=26,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._carregar_pedidos_selecionados_async,
        )
        btn_carregar_sel.pack(side="right")

        # Navegação entre Pedidos Carregados
        self.nav_frame = ctk.CTkFrame(self.left_frame)
        self.nav_frame.pack(fill="x", padx=15, pady=(0, 10))

        self.btn_anterior = ctk.CTkButton(
            self.nav_frame,
            text="◄ Anterior",
            width=80,
            state="disabled",
            command=self._pedido_anterior,
        )
        self.btn_anterior.pack(side="left", padx=5, pady=5)

        self.combo_pedidos = ctk.CTkComboBox(
            self.nav_frame,
            values=["Nenhum carregado"],
            command=self._selecionar_pedido_combo,
            state="disabled",
        )
        self.combo_pedidos.pack(
            side="left", fill="x", expand=True, padx=5, pady=5
        )

        self.btn_proximo = ctk.CTkButton(
            self.nav_frame,
            text="Próximo ►",
            width=80,
            state="disabled",
            command=self._proximo_pedido,
        )
        self.btn_proximo.pack(side="right", padx=5, pady=5)

        # 3. Parâmetros de Faturamento
        ctk.CTkLabel(
            self.left_frame,
            text="3. Parâmetros de Faturamento (Tempo Real)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(4, 4))

        self.lbl_pct = ctk.CTkLabel(
            self.left_frame, text="Porcentagem Nota (%):"
        )
        self.lbl_pct.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_pct = ctk.CTkEntry(
            self.left_frame, placeholder_text="Ex: 20"
        )
        self.entry_pct.pack(fill="x", padx=15, pady=(0, 4))
        self.entry_pct.bind("<KeyRelease>", lambda e: self._on_param_changed())

        self.lbl_cond_pgmt = ctk.CTkLabel(
            self.left_frame, text="Condição de Pagamento (opcional):"
        )
        self.lbl_cond_pgmt.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_cond_pgmt = ctk.CTkEntry(
            self.left_frame,
            placeholder_text="Deixe em branco para manter a do pedido",
        )
        self.entry_cond_pgmt.pack(fill="x", padx=15, pady=(0, 4))
        self.entry_cond_pgmt.bind("<KeyRelease>", lambda e: self._on_param_changed())

        self.lbl_transp = ctk.CTkLabel(self.left_frame, text="Transportadora:")
        self.lbl_transp.pack(anchor="w", padx=15, pady=(2, 0))
        self.combo_transportadora = ctk.CTkComboBox(
            self.left_frame,
            values=self.lista_transportadoras,
            command=self._on_change_transportadora,
        )
        self.combo_transportadora.pack(fill="x", padx=15, pady=(0, 4))

        self.lbl_mod = ctk.CTkLabel(
            self.left_frame, text="Modalidade de Frete:"
        )
        self.lbl_mod.pack(anchor="w", padx=15, pady=(2, 0))
        self.combo_mod_frete = ctk.CTkComboBox(
            self.left_frame,
            values=[
                "9 - Sem Frete",
                "0 - CIF (Emitente)",
                "1 - FOB (Destinatário)",
            ],
            command=self._on_change_modalidade,
        )
        self.combo_mod_frete.pack(fill="x", padx=15, pady=(0, 4))

        self.lbl_cotacao = ctk.CTkLabel(
            self.left_frame, text="Valor da Cotação (R$):"
        )
        self.lbl_cotacao.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_cotacao = ctk.CTkEntry(
            self.left_frame, placeholder_text="0.00"
        )
        self.entry_cotacao.pack(fill="x", padx=15, pady=(0, 4))
        self.entry_cotacao.bind("<KeyRelease>", lambda e: self._on_param_changed())

        self.vol_peso_frame = ctk.CTkFrame(
            self.left_frame, fg_color="transparent"
        )
        self.vol_peso_frame.pack(fill="x", padx=15, pady=2)

        self.entry_volumes = ctk.CTkEntry(
            self.vol_peso_frame, placeholder_text="Volumes (ex: 1)"
        )
        self.entry_volumes.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.entry_volumes.bind("<KeyRelease>", lambda e: self._on_param_changed())

        self.entry_peso = ctk.CTkEntry(
            self.vol_peso_frame, placeholder_text="Peso (kg)"
        )
        self.entry_peso.pack(side="right", fill="x", expand=True, padx=(5, 0))
        self.entry_peso.bind("<KeyRelease>", lambda e: self._on_param_changed())

        # Checkbox Frete Grátis
        self.var_frete_gratis = tk.BooleanVar(value=False)
        self.chk_frete_gratis = ctk.CTkCheckBox(
            self.left_frame,
            text="🎁 Frete Grátis (Zerar Frete na Nota)",
            variable=self.var_frete_gratis,
            command=self._on_param_changed,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#81c784",
        )
        self.chk_frete_gratis.pack(anchor="w", padx=15, pady=(6, 4))

        # Espaçador
        ctk.CTkFrame(self.left_frame, height=5, fg_color="transparent").pack(pady=2)

        # Botões de Envio
        self.btn_enviar = ctk.CTkButton(
            self.left_frame,
            text="🚀 Enviar Pré-Nota Atual",
            fg_color="#1f6aa5",
            hover_color="#144870",
            height=36,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._enviar_omie_notion_async,
        )
        self.btn_enviar.pack(fill="x", padx=15, pady=(0, 5))

        self.btn_enviar_todos = ctk.CTkButton(
            self.left_frame,
            text="⚡ Enviar Todos os Selecionados em Lote",
            fg_color="#2b8a3e",
            hover_color="#1e632c",
            height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._enviar_lote_async,
        )
        self.btn_enviar_todos.pack(fill="x", padx=15, pady=(0, 12))

        # ------------------------------------------------------------------
        # Lado Direito: Tabview (Resumo / Itens / Configurações)
        # ------------------------------------------------------------------
        self.right_frame = ctk.CTkFrame(self.main_container)
        self.right_frame.pack(
            side="right", fill="both", expand=True, padx=(10, 0)
        )

        # Cards Superiores
        self.cards_frame = ctk.CTkFrame(
            self.right_frame, fg_color="transparent"
        )
        self.cards_frame.pack(fill="x", padx=15, pady=(10, 5))

        self.card_pedido = ctk.CTkFrame(self.cards_frame, fg_color="#2a2d32")
        self.card_pedido.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ctk.CTkLabel(
            self.card_pedido,
            text="VALOR DO PEDIDO",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="gray",
        ).pack(pady=(6, 0))
        self.lbl_card_pedido = ctk.CTkLabel(
            self.card_pedido,
            text="R$ 0,00",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self.lbl_card_pedido.pack(pady=(0, 6))

        self.card_nf = ctk.CTkFrame(self.cards_frame, fg_color="#1f3d2b")
        self.card_nf.pack(side="right", fill="x", expand=True, padx=(5, 0))
        ctk.CTkLabel(
            self.card_nf,
            text="VALOR NOTA (NF)",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#81c784",
        ).pack(pady=(6, 0))
        self.lbl_card_nf = ctk.CTkLabel(
            self.card_nf,
            text="R$ 0,00",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#a5d6a7",
        )
        self.lbl_card_nf.pack(pady=(0, 6))

        # Tabview
        self.tabview = ctk.CTkTabview(self.right_frame)
        self.tabview.pack(fill="both", expand=True, padx=15, pady=(0, 5))

        self.tab_resumo = self.tabview.add("Resumo Detalhado")
        self.tab_itens = self.tabview.add("Itens do Pedido")
        self.tab_config = self.tabview.add("Configurações / JSONs")

        # Aba Resumo
        self.txt_resumo = ctk.CTkTextbox(
            self.tab_resumo, font=ctk.CTkFont(family="Consolas", size=13)
        )
        self.txt_resumo.pack(fill="both", expand=True)
        self.txt_resumo.insert("1.0", "Selecione e carregue os pedidos na lista à esquerda...")
        self.txt_resumo.configure(state="disabled")

        # Aba Itens
        self._montar_aba_itens()

        # Aba Configurações
        self._montar_aba_config()

        # Barra de Progresso
        self.progress_bar = ctk.CTkProgressBar(self.right_frame, height=6)
        self.progress_bar.pack(fill="x", padx=15, pady=(0, 2))
        self.progress_bar.set(0)

        # Log e Exportação
        self.log_header_frame = ctk.CTkFrame(
            self.right_frame, fg_color="transparent"
        )
        self.log_header_frame.pack(fill="x", padx=15, pady=(2, 2))

        ctk.CTkLabel(
            self.log_header_frame,
            text="Log de Execução",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(side="left")

        self.btn_exportar_log = ctk.CTkButton(
            self.log_header_frame,
            text="📊 Exportar Histórico (CSV)",
            width=150,
            height=24,
            font=ctk.CTkFont(size=11),
            command=self._exportar_historico_csv,
        )
        self.btn_exportar_log.pack(side="right")

        self.txt_log = ctk.CTkTextbox(
            self.right_frame, height=110, font=ctk.CTkFont(family="Consolas", size=11)
        )
        self.txt_log.pack(fill="x", padx=15, pady=(0, 10))

    def _atualizar_lista_arquivos_locais(self):
        """Varre a pasta 'pedidos/' e lê os números e datas de modificação dos arquivos."""
        path_pedidos = Path("pedidos")
        path_pedidos.mkdir(exist_ok=True)

        arquivos = sorted(
            list(path_pedidos.glob("*.html")),
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )

        self.todos_arquivos_locais.clear()
        for f in arquivos:
            data_mtime = datetime.fromtimestamp(f.stat().st_mtime)
            data_hora_str = data_mtime.strftime("%d/%m/%Y %H:%M")
            self.todos_arquivos_locais.append((f.stem, data_hora_str))

        self._desenhar_checkboxes_locais(self.todos_arquivos_locais)

    def _desenhar_checkboxes_locais(self, lista_tuplas_exibir, limite=50):
        """Desenha até 'limite' checkboxes para evitar travamento com muitos arquivos."""
        for widget in self.frame_lista_locais.winfo_children():
            widget.destroy()

        self.dict_checkboxes_locais.clear()

        if not lista_tuplas_exibir:
            ctk.CTkLabel(
                self.frame_lista_locais,
                text="Nenhum pedido local correspondente",
                text_color="gray",
            ).pack(pady=10)
            return

        total = len(lista_tuplas_exibir)
        exibir = lista_tuplas_exibir[:limite]

        if total > limite:
            ctk.CTkLabel(
                self.frame_lista_locais,
                text=f"Mostrando {limite} de {total} pedidos (digite para filtrar)...",
                text_color="#9aa0a6",
                font=ctk.CTkFont(size=10, slant="italic"),
            ).pack(anchor="w", padx=5, pady=(0, 4))

        for num, dt_str in exibir:
            var = tk.BooleanVar(value=(num in self.selecionados_locais))
            chk = ctk.CTkCheckBox(
                self.frame_lista_locais,
                text=f"Pedido {num}  ({dt_str})",
                variable=var,
                font=ctk.CTkFont(size=11),
                command=lambda n=num, v=var: self._toggle_selecao_local(n, v),
            )
            chk.pack(anchor="w", padx=5, pady=2)
            self.dict_checkboxes_locais[num] = var

    def _agendar_filtro_locais(self):
        """Aguarda 250ms após a última tecla digitada antes de filtrar a lista."""
        if self._timer_busca is not None:
            self.after_cancel(self._timer_busca)
        self._timer_busca = self.after(250, self._filtrar_lista_locais_em_tempo_real)

    def _toggle_selecao_local(self, num, var):
        """Mantém o registro persistente dos pedidos marcados mesmo ao filtrar."""
        if var.get():
            self.selecionados_locais.add(num)
        else:
            self.selecionados_locais.discard(num)

    def _filtrar_lista_locais_em_tempo_real(self):
        self._timer_busca = None
        texto = self.var_busca.get().strip().lower()
        if not texto:
            self._desenhar_checkboxes_locais(self.todos_arquivos_locais)
            return

        termos = [t.strip() for t in texto.split(",") if t.strip()]

        filtrados = [
            (num, dt)
            for num, dt in self.todos_arquivos_locais
            if any(termo in num.lower() for termo in termos)
        ]

        self._desenhar_checkboxes_locais(filtrados)

    def _marcar_todos_locais(self):
        for num, var in self.dict_checkboxes_locais.items():
            var.set(True)
            self.selecionados_locais.add(num)

    def _desmarcar_todos_locais(self):
        for var in self.dict_checkboxes_locais.values():
            var.set(False)
        self.selecionados_locais.clear()

    def _carregar_pedidos_selecionados_async(self):
        selecionados = list(self.selecionados_locais)

        if not selecionados:
            self._log("⚠️ Marque ao menos um pedido na lista para carregar.")
            return

        self._log(
            f"📥 Carregando e parseando {len(selecionados)} pedido(s) selecionado(s)..."
        )
        self._iniciar_progresso()

        threading.Thread(
            target=self._worker_processar_selecionados,
            args=(selecionados,),
            daemon=True,
        ).start()

    def _worker_processar_selecionados(self, selecionados):
        novos_pedidos = {}
        numeros_sucesso = []

        for num in selecionados:
            try:
                pedido = PreNota(num)

                if getattr(pedido, "valor_pedido", None) is None:
                    try:
                        pedido.extrai_produtos()
                    except Exception:
                        pedido.valor_pedido = 0.0

                if getattr(pedido, "frete_tabelado", None) is None:
                    try:
                        pedido.calcula_frete_tabelado()
                    except Exception:
                        pedido.frete_tabelado = 0.0

                # Passa o callback do popup GUI para eventuais inputs faltantes
                pedido.mapear_codigos_locais(input_callback=self.pedir_input_gui)

                novos_pedidos[num] = pedido
                numeros_sucesso.append(num)
                if num not in self.status_pedidos:
                    self.status_pedidos[num] = "⏳"

            except Exception as e:
                self._log(f"Erro ao processar pedido selecionado {num}: {e}")

        if numeros_sucesso:
            self.pedidos_carregados = novos_pedidos
            self.lista_numeros = numeros_sucesso
            self.indice_atual = 0

            self.after(0, self._atualizar_controles_navegacao)
            self.after(0, self._exibir_pedido_selecionado)
            self._log(
                f"✅ {len(numeros_sucesso)} pedido(s) carregado(s) com sucesso!"
            )
        else:
            self._log("⚠️ Nenhum pedido pôde ser carregado.")

        self._parar_progresso()

    def _baixar_pedidos_mercus_async(self):
        texto_input = self.entry_numero_pedido.get().strip()
        if not texto_input:
            self._log("⚠️ Digite ao menos um número de pedido para download.")
            return

        numeros = [n.strip() for n in texto_input.split(",") if n.strip()]

        self.btn_buscar.configure(state="disabled")
        self._iniciar_progresso()
        self._log(
            f"Iniciando download no Mercus para {len(numeros)} pedido(s)..."
        )

        threading.Thread(
            target=self._worker_baixar_mercus,
            args=(numeros,),
            daemon=True,
        ).start()

    def _worker_baixar_mercus(self, numeros):
        for num in numeros:
            try:
                self._log(f"Baixando HTML do Mercus para o pedido {num}...")
                sucesso = PreNota.baixar_html_mercus(num)
                if sucesso:
                    self._log(f"✅ Pedido {num} baixado com sucesso!")
                else:
                    self._log(f"❌ Falha ao baixar pedido {num}.")
            except Exception as e:
                self._log(f"❌ Erro ao baixar pedido {num}: {e}")

        self.after(0, self._atualizar_lista_arquivos_locais)
        self.after(0, lambda: self._marcar_especificos(numeros))

        self._parar_progresso()
        self.btn_buscar.configure(state="normal")

    def _marcar_especificos(self, numeros):
        for num in numeros:
            self.selecionados_locais.add(num)
            if num in self.dict_checkboxes_locais:
                self.dict_checkboxes_locais[num].set(True)

    def _montar_aba_itens(self):
        style = ttk.Style()
        style.theme_use("default")
        style.configure(
            "Treeview",
            background="#2a2d32",
            foreground="white",
            rowheight=25,
            fieldbackground="#2a2d32",
        )
        style.map("Treeview", background=[("selected", "#1f6aa5")])
        style.configure(
            "Treeview.Heading",
            background="#1f1f1f",
            foreground="white",
            font=("Arial", 10, "bold"),
        )

        colunas = ("codigo", "descricao", "qtde", "preco", "subtotal", "omie")
        self.tree_itens = ttk.Treeview(
            self.tab_itens, columns=colunas, show="headings"
        )

        self.tree_itens.heading("codigo", text="Código")
        self.tree_itens.heading("descricao", text="Descrição")
        self.tree_itens.heading("qtde", text="Qtd")
        self.tree_itens.heading("preco", text="Preço Líq.")
        self.tree_itens.heading("subtotal", text="Subtotal")
        self.tree_itens.heading("omie", text="Cód. Omie")

        self.tree_itens.column("codigo", width=80, anchor="center")
        self.tree_itens.column("descricao", width=220, anchor="w")
        self.tree_itens.column("qtde", width=50, anchor="center")
        self.tree_itens.column("preco", width=80, anchor="e")
        self.tree_itens.column("subtotal", width=90, anchor="e")
        self.tree_itens.column("omie", width=90, anchor="center")

        scrollbar = ttk.Scrollbar(
            self.tab_itens,
            orient="vertical",
            command=self.tree_itens.yview,
        )
        self.tree_itens.configure(yscroll=scrollbar.set)

        self.tree_itens.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _montar_aba_config(self):
        ctk.CTkLabel(
            self.tab_config,
            text="Adicionar / Cadastrar Nova Transportadora",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=10, pady=(10, 5))

        f_transp = ctk.CTkFrame(self.tab_config, fg_color="transparent")
        f_transp.pack(fill="x", padx=10, pady=5)

        self.entry_add_transp_nome = ctk.CTkEntry(
            f_transp, placeholder_text="Nome da Transportadora"
        )
        self.entry_add_transp_nome.pack(
            side="left", fill="x", expand=True, padx=(0, 5)
        )

        self.entry_add_transp_cod = ctk.CTkEntry(
            f_transp, placeholder_text="Código Omie"
        )
        self.entry_add_transp_cod.pack(
            side="left", fill="x", expand=True, padx=5
        )

        btn_salvar_transp = ctk.CTkButton(
            f_transp,
            text="Salvar",
            width=80,
            command=self._salvar_nova_transportadora_json,
        )
        btn_salvar_transp.pack(side="right", padx=(5, 0))

        ctk.CTkLabel(
            self.tab_config,
            text="Adicionar Produto Substituto (substituto.json)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=10, pady=(20, 5))

        f_sub = ctk.CTkFrame(self.tab_config, fg_color="transparent")
        f_sub.pack(fill="x", padx=10, pady=5)

        self.entry_add_sub_de = ctk.CTkEntry(
            f_sub, placeholder_text="Código Mercus"
        )
        self.entry_add_sub_de.pack(
            side="left", fill="x", expand=True, padx=(0, 5)
        )

        self.entry_add_sub_para = ctk.CTkEntry(
            f_sub, placeholder_text="Substituir por (Cód. Omie)"
        )
        self.entry_add_sub_para.pack(side="left", fill="x", expand=True, padx=5)

        btn_salvar_sub = ctk.CTkButton(
            f_sub, text="Salvar", width=80, command=self._salvar_substituto_json
        )
        btn_salvar_sub.pack(side="right", padx=(5, 0))

    def _log(self, mensagem):
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"> {mensagem}\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _iniciar_progresso(self):
        self.progress_bar.configure(mode="indeterminate")
        self.progress_bar.start()

    def _parar_progresso(self):
        self.progress_bar.stop()
        self.progress_bar.configure(mode="determinate")
        self.progress_bar.set(1.0)

    def _atualizar_resumo_texto(self, texto):
        self.txt_resumo.configure(state="normal")
        self.txt_resumo.delete("1.0", "end")
        self.txt_resumo.insert("1.0", texto)
        self.txt_resumo.configure(state="disabled")

    def _on_param_changed(self):
        if not self._carregando_ui:
            self._calcular_faturamento()

    def _on_change_modalidade(self, choice):
        if choice.startswith("9"):
            self.entry_cotacao.delete(0, "end")
            self.entry_cotacao.configure(state="disabled")
        else:
            self.entry_cotacao.configure(state="normal")
        if not self._carregando_ui:
            self._calcular_faturamento()

    def _on_change_transportadora(self, choice):
        if not self._carregando_ui:
            self._calcular_faturamento()

    @property
    def pedido_atual(self) -> PreNota:
        if self.lista_numeros and 0 <= self.indice_atual < len(self.lista_numeros):
            num = self.lista_numeros[self.indice_atual]
            return self.pedidos_carregados.get(num)
        return None

    def _atualizar_controles_navegacao(self):
        if not self.lista_numeros:
            self.combo_pedidos.configure(
                values=["Nenhum carregado"], state="disabled"
            )
            self.btn_anterior.configure(state="disabled")
            self.btn_proximo.configure(state="disabled")
            return

        opcoes_combo = [
            f"{num} [{self.status_pedidos.get(num, '⏳')}]"
            for num in self.lista_numeros
        ]

        self.combo_pedidos.configure(values=opcoes_combo, state="readonly")
        self.combo_pedidos.set(opcoes_combo[self.indice_atual])

        self.btn_anterior.configure(
            state="normal" if self.indice_atual > 0 else "disabled"
        )
        self.btn_proximo.configure(
            state="normal"
            if self.indice_atual < len(self.lista_numeros) - 1
            else "disabled"
        )

    def _pedido_anterior(self):
        if self.indice_atual > 0:
            self.indice_atual -= 1
            self._atualizar_controles_navegacao()
            self._exibir_pedido_selecionado()

    def _proximo_pedido(self):
        if self.indice_atual < len(self.lista_numeros) - 1:
            self.indice_atual += 1
            self._atualizar_controles_navegacao()
            self._exibir_pedido_selecionado()

    def _selecionar_pedido_combo(self, escolha):
        num_limpo = escolha.split(" ")[0]
        if num_limpo in self.lista_numeros:
            self.indice_atual = self.lista_numeros.index(num_limpo)
            self._atualizar_controles_navegacao()
            self._exibir_pedido_selecionado()

    def _exibir_pedido_selecionado(self):
        p = self.pedido_atual
        if not p:
            return

        self._carregando_ui = True

        pct_padrao = p.porcentagem if getattr(p, "porcentagem", None) else "20"
        self.entry_pct.delete(0, "end")
        self.entry_pct.insert(0, pct_padrao)

        cond_atual = getattr(p, "condicao_pagamento", "")
        self.entry_cond_pgmt.delete(0, "end")
        self.entry_cond_pgmt.configure(
            placeholder_text=f"Atual: {cond_atual}" if cond_atual else "Manter atual"
        )

        self.entry_cotacao.delete(0, "end")
        if getattr(p, "valor_cotacao", 0.0) > 0:
            self.entry_cotacao.insert(0, f"{p.valor_cotacao:.2f}")

        self.entry_volumes.delete(0, "end")
        if getattr(p, "volumes", None):
            self.entry_volumes.insert(0, str(p.volumes))

        self.entry_peso.delete(0, "end")
        if getattr(p, "peso_bruto", None):
            self.entry_peso.insert(0, str(p.peso_bruto))

        # Sincroniza estado do Checkbox de Frete Grátis
        if getattr(p, "frete_gratis", False):
            self.chk_frete_gratis.select()
        else:
            self.chk_frete_gratis.deselect()

        transp_pedido = getattr(p, "transportadora", "")
        if transp_pedido in self.dict_transportadoras:
            self.combo_transportadora.set(transp_pedido)
        elif transp_pedido and transp_pedido not in ["False", "Sem Transportadora"]:
            self.combo_transportadora.set(transp_pedido)
        else:
            self.combo_transportadora.set("--------")

        mod_pedido = str(getattr(p, "mod_frete", "9"))
        if mod_pedido == "0":
            self.combo_mod_frete.set("0 - CIF (Emitente)")
        elif mod_pedido == "1":
            self.combo_mod_frete.set("1 - FOB (Destinatário)")
        else:
            self.combo_mod_frete.set("9 - Sem Frete")

        self._carregando_ui = False

        self._popula_tabela_itens(p)
        self._calcular_faturamento()

    def _popula_tabela_itens(self, pedido: PreNota):
        for row in self.tree_itens.get_children():
            self.tree_itens.delete(row)

        if hasattr(pedido, "produtos") and pedido.produtos is not None:
            for _, r in pedido.produtos.iterrows():
                subtotal = float(r["Qtde."]) * float(r["Preço Líq."])
                self.tree_itens.insert(
                    "",
                    "end",
                    values=(
                        r.get("Código", ""),
                        r.get("Descrição", ""),
                        r.get("Qtde.", ""),
                        f"R$ {float(r.get('Preço Líq.', 0)):,.2f}",
                        f"R$ {subtotal:,.2f}",
                        r.get("codigo_omie", "N/A"),
                    ),
                )

    def _calcular_faturamento(self):
        p = self.pedido_atual
        if not p:
            return

        if getattr(p, "valor_pedido", None) is None:
            p.valor_pedido = 0.0
        if getattr(p, "frete_tabelado", None) is None:
            p.frete_tabelado = 0.0

        pct_in = self.entry_pct.get().strip()
        cond_pgmt_in = self.entry_cond_pgmt.get().strip()
        mod_sel = self.combo_mod_frete.get().split(" ")[0]

        cot_raw = self.entry_cotacao.get().strip().replace(",", ".")
        try:
            cot_float = float(cot_raw) if cot_raw else 0.0
        except ValueError:
            cot_float = 0.0

        vol_raw = self.entry_volumes.get().strip()
        try:
            vol_int = int(vol_raw) if vol_raw else 1
        except ValueError:
            vol_int = 1

        peso_raw = self.entry_peso.get().strip().replace(",", ".")
        try:
            peso_float = float(peso_raw) if peso_raw else 0.0
        except ValueError:
            peso_float = 0.0

        transp_sel = self.combo_transportadora.get().strip()

        if transp_sel == "--------" or not transp_sel:
            p.transportadora = "Sem Transportadora"
            p.cod_transportadora = False
        else:
            p.transportadora = transp_sel
            if transp_sel in self.dict_transportadoras:
                p.cod_transportadora = self.dict_transportadoras[transp_sel][
                    "codigo"
                ]
            else:
                p.cod_transportadora = False
        frete_gratis_sel = self.var_frete_gratis.get()

        p.calcular_ajustes_faturamento(
            pct_input=pct_in,
            cond_pgmt_input=cond_pgmt_in,
            mod_frete=mod_sel,
            volumes=vol_int,
            valor_cotacao=cot_float,
            peso_bruto=peso_float,
            frete_gratis=frete_gratis_sel,
        )

        frete_tabelado = float(getattr(p, "frete_tabelado", 0.0) or 0.0)
        valor_cotacao = float(getattr(p, "valor_cotacao", 0.0) or 0.0)
        frete_nota = float(getattr(p, "frete_nota", 0.0) or 0.0)
        valor_pedido = float(getattr(p, "valor_pedido", 0.0) or 0.0)
        valor_nf = float(getattr(p, "valor_nf", 0.0) or 0.0)
        pct_fat = float(getattr(p, "pct_faturamento", 0.2) or 0.2)

        self.lbl_card_pedido.configure(text=f"R$ {valor_pedido:,.2f}")
        self.lbl_card_nf.configure(text=f"R$ {valor_nf:,.2f}")

        mod_map = {"0": "CIF", "1": "FOB", "9": "SEM FRETE"}
        mod_desc = mod_map.get(str(p.mod_frete), "N/A")

        status_str = self.status_pedidos.get(p.numero, "⏳")

        # Dados estendidos do Cliente e Vendedor
        cliente_obj = getattr(p, "cliente", None)
        nome_cliente = getattr(cliente_obj, "nome", "N/A") if cliente_obj else "N/A"
        cidade_cliente = getattr(cliente_obj, "cidade", "N/A") if cliente_obj else "N/A"
        estado_cliente = getattr(cliente_obj, "estado", "N/A") if cliente_obj else "N/A"
        vendedor_nome = getattr(p, "vendedor", "N/A")
        vendedor_equipe = getattr(p, "time", "N/A")

        resumo = (
            f"PEDIDO: {p.numero}  [{status_str}]  ({self.indice_atual + 1}/{len(self.lista_numeros)})\n"
            f"{'=' * 52}\n"
            f"Cliente:        {nome_cliente}\n"
            f"Cidade / UF:    {cidade_cliente} - {estado_cliente}\n"
            f"Vendedor:       {vendedor_nome}  (Equipe: {vendedor_equipe})\n"
            f"Pagamento:      {getattr(p, 'condicao_pagamento', '')}\n"
            f"Transportadora: {p.transportadora}\n"
            f"Tabela:         {getattr(p, 'tabela_mercos', '')}\n"
            f"{'-' * 52}\n"
            f"Modalidade:     {mod_desc}\n"
            f"Volumes:        {p.volumes}\n"
            f"Peso Bruto:     {p.peso_bruto} kg\n"
            f"Frete Tabelado: R$ {frete_tabelado:,.2f}\n"
            f"Valor Cotação:  R$ {valor_cotacao:,.2f}\n"
            f"Frete na Nota:  R$ {frete_nota:,.2f}\n"
            f"{'-' * 52}\n"
            f"Valor Pedido:   R$ {valor_pedido:,.2f}\n"
            f"Valor NF ({pct_fat * 100:.1f}%): R$ {valor_nf:,.2f}\n"
            f"Observação Interna: {getattr(p, 'observacao_interna', '')}\n"
            f"Informações Adicionais: {getattr(p, 'informacoes_adicionais', '')}\n"
        )

        self._atualizar_resumo_texto(resumo)

    def _enviar_omie_notion_async(self):
        if not self.pedido_atual:
            self._log("⚠️ Nenhum pedido selecionado.")
            return

        self.btn_enviar.configure(state="disabled")
        self.btn_enviar_todos.configure(state="disabled")
        self._iniciar_progresso()

        threading.Thread(
            target=self._worker_enviar_unico,
            args=(self.pedido_atual,),
            daemon=True,
        ).start()

    def _worker_enviar_unico(self, pedido):
        try:
            self._log(f"Deletando pré-nota anterior do pedido {pedido.numero}...")
            pedido.deletar_prenota_omie()

            self._log(f"Enviando pré-nota {pedido.numero} para Omie...")
            if pedido.enviar_prenota_omie():
                self._log(f"Sincronizando pedido {pedido.numero} com Notion...")
                pedido.sincronizar_notion()

                self.status_pedidos[pedido.numero] = "✅"
                self.after(0, self._atualizar_controles_navegacao)
                self.after(0, self._calcular_faturamento)

                self._log(f"✅ PEDIDO {pedido.numero} ENVIADO COM SUCESSO!")
                logging.info(f"SUCESSO | Pedido {pedido.numero} enviado via GUI")
            else:
                self._log(f"❌ Erro ao enviar pré-nota {pedido.numero}.")
        except Exception as e:
            self._log(f"❌ Exceção ao enviar: {e}")
        finally:
            self._parar_progresso()
            self.btn_enviar.configure(state="normal")
            self.btn_enviar_todos.configure(state="normal")

    def _enviar_lote_async(self):
        if not self.lista_numeros:
            self._log("⚠️ Nenhum pedido carregado para envio em lote.")
            return

        self.btn_enviar.configure(state="disabled")
        self.btn_enviar_todos.configure(state="disabled")
        self._iniciar_progresso()

        threading.Thread(target=self._worker_enviar_lote, daemon=True).start()

    def _worker_enviar_lote(self):
        total = len(self.lista_numeros)
        self._log(f"⚡ Iniciando envio em lote para {total} pedido(s)...")

        for idx, num in enumerate(self.lista_numeros):
            p = self.pedidos_carregados.get(num)
            if not p:
                continue

            self._log(f"[{idx+1}/{total}] Processando pedido {num}...")
            try:
                p.deletar_prenota_omie()
                if p.enviar_prenota_omie():
                    p.sincronizar_notion()
                    self.status_pedidos[num] = "✅"
                    self._log(f"✅ Pedido {num} enviado com sucesso!")
                    logging.info(f"SUCESSO LOTE | Pedido {num} enviado via GUI")
                else:
                    self._log(f"❌ Falha no envio do pedido {num}.")
            except Exception as e:
                self._log(f"❌ Erro no pedido {num}: {e}")

            self.after(0, self._atualizar_controles_navegacao)

        self._log("🎉 Envio em lote concluído!")
        self._parar_progresso()
        self.after(0, self._calcular_faturamento)
        self.btn_enviar.configure(state="normal")
        self.btn_enviar_todos.configure(state="normal")

    def _salvar_nova_transportadora_json(self):
        nome = self.entry_add_transp_nome.get().strip().upper()
        cod = self.entry_add_transp_cod.get().strip()

        if not nome or not cod:
            self._log("⚠️ Preencha o nome e o código da transportadora.")
            return

        try:
            dict_t = self._carregar_dict_transportadoras()
            dict_t[nome] = {
                "codigo": int(cod),
                "razao_social": nome,
                "email": "na",
            }

            with open("transportadoras.json", "w", encoding="utf-8") as f:
                json.dump(dict_t, f, indent=4, ensure_ascii=False)

            self.dict_transportadoras = dict_t
            self.lista_transportadoras = ["--------"] + list(dict_t.keys())
            self.combo_transportadora.configure(values=self.lista_transportadoras)

            self.entry_add_transp_nome.delete(0, "end")
            self.entry_add_transp_cod.delete(0, "end")
            self._log(f"✅ Transportadora {nome} adicionada em transportadoras.json!")
        except Exception as e:
            self._log(f"❌ Erro ao salvar transportadora: {e}")

    def _salvar_substituto_json(self):
        de_cod = self.entry_add_sub_de.get().strip()
        para_cod = self.entry_add_sub_para.get().strip()

        if not de_cod or not para_cod:
            self._log("⚠️ Preencha o código de origem e destino.")
            return

        try:
            with open("substituto.json", "r", encoding="utf-8") as f:
                subs = json.load(f)

            subs[de_cod] = para_cod

            with open("substituto.json", "w", encoding="utf-8") as f:
                json.dump(subs, f, indent=4, ensure_ascii=False)

            self.entry_add_sub_de.delete(0, "end")
            self.entry_add_sub_para.delete(0, "end")
            self._log(f"✅ Substituto {de_cod} -> {para_cod} salvo!")
        except Exception as e:
            self._log(f"❌ Erro ao salvar substituto: {e}")

    def _exportar_historico_csv(self):
        caminho_salvar = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("Arquivo CSV", "*.csv")],
            initialfile=f"historico_prenotas_{datetime.now().strftime('%Y%m%d')}.csv",
        )

        if not caminho_salvar:
            return

        try:
            with open(caminho_salvar, "w", newline="", encoding="utf-8-sig") as f_csv:
                writer = csv.writer(f_csv, delimiter=";")
                writer.writerow([
                    "Pedido",
                    "Cliente",
                    "Cidade",
                    "UF",
                    "Vendedor",
                    "Equipe",
                    "Transportadora",
                    "Modalidade",
                    "Valor Pedido",
                    "Valor NF",
                    "Status Envio",
                ])

                for num in self.lista_numeros:
                    p = self.pedidos_carregados.get(num)
                    if p:
                        c_obj = getattr(p, "cliente", None)
                        writer.writerow([
                            p.numero,
                            getattr(c_obj, "nome", "") if c_obj else "",
                            getattr(c_obj, "cidade", "") if c_obj else "",
                            getattr(c_obj, "estado", "") if c_obj else "",
                            getattr(p, "vendedor", ""),
                            getattr(p, "time", ""),
                            getattr(p, "transportadora", ""),
                            getattr(p, "mod_frete", ""),
                            getattr(p, "valor_pedido", 0.0),
                            getattr(p, "valor_nf", 0.0),
                            self.status_pedidos.get(num, "Pendente"),
                        ])

            self._log(f"📊 Histórico exportado com sucesso para: {caminho_salvar}")
        except Exception as e:
            self._log(f"❌ Erro ao exportar histórico: {e}")


if __name__ == "__main__":
    app = SistemaPreNotasApp()
    app.mainloop()