import csv
from datetime import datetime
import json
import logging
import os
from pathlib import Path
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


class SistemaPreNotasApp(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("Sistema de Pré-Notas 2.0")
        self.geometry("1100x900")
        self.minsize(1000, 800)

        # Controle de múltiplos pedidos e status
        self.pedidos_carregados = {}  # {numero: objeto_PreNota}
        self.status_pedidos = {}  # {numero: "✅" ou "⏳"}
        self.lista_numeros = []
        self.indice_atual = 0

        # Carrega dados locais
        self.dict_transportadoras = self._carregar_dict_transportadoras()
        self.lista_transportadoras = ["--------"] + list(
            self.dict_transportadoras.keys()
        )

        self._criar_layout()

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
        # Lado Esquerdo: Formulário e Entradas
        # ------------------------------------------------------------------
        self.left_frame = ctk.CTkFrame(self.main_container, width=440)
        self.left_frame.pack(side="left", fill="both", padx=(0, 10), pady=0)

        # 1. Localizar Pedidos
        ctk.CTkLabel(
            self.left_frame,
            text="1. Localizar Pedido(s)",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(10, 5))

        self.search_frame = ctk.CTkFrame(
            self.left_frame, fg_color="transparent"
        )
        self.search_frame.pack(fill="x", padx=15, pady=2)

        self.entry_numero_pedido = ctk.CTkEntry(
            self.search_frame,
            placeholder_text="Ex: 17039 ou 17039, 17040, 17041",
        )
        self.entry_numero_pedido.pack(
            side="left", fill="x", expand=True, padx=(0, 5)
        )

        self.btn_buscar = ctk.CTkButton(
            self.search_frame,
            text="Carregar",
            width=90,
            command=self._carregar_pedidos_async,
        )
        self.btn_buscar.pack(side="right")

        self.chk_redownload_var = tk.BooleanVar(value=False)
        self.chk_redownload = ctk.CTkCheckBox(
            self.left_frame,
            text="Forçar re-download do HTML (Mercus)",
            variable=self.chk_redownload_var,
            font=ctk.CTkFont(size=12),
        )
        self.chk_redownload.pack(anchor="w", padx=15, pady=(4, 6))

        # Navegação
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

        # 2. Parâmetros de Faturamento
        ctk.CTkLabel(
            self.left_frame,
            text="2. Parâmetros de Faturamento",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(5, 5))

        self.lbl_pct = ctk.CTkLabel(
            self.left_frame, text="Porcentagem Nota (%):"
        )
        self.lbl_pct.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_pct = ctk.CTkEntry(
            self.left_frame, placeholder_text="Ex: 20"
        )
        self.entry_pct.pack(fill="x", padx=15, pady=(0, 5))

        self.lbl_cond_pgmt = ctk.CTkLabel(
            self.left_frame, text="Condição de Pagamento (opcional):"
        )
        self.lbl_cond_pgmt.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_cond_pgmt = ctk.CTkEntry(
            self.left_frame,
            placeholder_text="Deixe em branco para manter a do pedido",
        )
        self.entry_cond_pgmt.pack(fill="x", padx=15, pady=(0, 5))

        self.lbl_transp = ctk.CTkLabel(self.left_frame, text="Transportadora:")
        self.lbl_transp.pack(anchor="w", padx=15, pady=(2, 0))
        self.combo_transportadora = ctk.CTkComboBox(
            self.left_frame,
            values=self.lista_transportadoras,
            command=self._on_change_transportadora,
        )
        self.combo_transportadora.pack(fill="x", padx=15, pady=(0, 5))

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
        self.combo_mod_frete.pack(fill="x", padx=15, pady=(0, 5))

        self.lbl_cotacao = ctk.CTkLabel(
            self.left_frame, text="Valor da Cotação (R$):"
        )
        self.lbl_cotacao.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_cotacao = ctk.CTkEntry(
            self.left_frame, placeholder_text="0.00"
        )
        self.entry_cotacao.pack(fill="x", padx=15, pady=(0, 5))

        self.vol_peso_frame = ctk.CTkFrame(
            self.left_frame, fg_color="transparent"
        )
        self.vol_peso_frame.pack(fill="x", padx=15, pady=2)

        self.entry_volumes = ctk.CTkEntry(
            self.vol_peso_frame, placeholder_text="Volumes (ex: 1)"
        )
        self.entry_volumes.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.entry_peso = ctk.CTkEntry(
            self.vol_peso_frame, placeholder_text="Peso (kg)"
        )
        self.entry_peso.pack(side="right", fill="x", expand=True, padx=(5, 0))

        self.btn_calcular = ctk.CTkButton(
            self.left_frame,
            text="Recalcular Pedido Atual",
            fg_color="gray",
            hover_color="#555555",
            command=self._calcular_faturamento,
        )
        self.btn_calcular.pack(fill="x", padx=15, pady=(8, 6))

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
            text="⚡ Enviar Todos os Pedidos em Lote",
            fg_color="#2b8a3e",
            hover_color="#1e632c",
            height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._enviar_lote_async,
        )
        self.btn_enviar_todos.pack(fill="x", padx=15, pady=(0, 10))

        # ------------------------------------------------------------------
        # Lado Direito: Tabview (Resumo / Itens do Pedido / Configurações)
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

        # --- Aba 1: Resumo ---
        self.txt_resumo = ctk.CTkTextbox(
            self.tab_resumo, font=ctk.CTkFont(family="Consolas", size=13)
        )
        self.txt_resumo.pack(fill="both", expand=True)
        self.txt_resumo.insert("1.0", "Aguardando carregamento de pedidos...")
        self.txt_resumo.configure(state="disabled")

        # --- Aba 2: Tabela de Itens ---
        self._montar_aba_itens()

        # --- Aba 3: Configurações ---
        self._montar_aba_config()

        # Barra de Progresso
        self.progress_bar = ctk.CTkProgressBar(self.right_frame, height=6)
        self.progress_bar.pack(fill="x", padx=15, pady=(0, 2))
        self.progress_bar.set(0)

        # Log e Botão de Exportação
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
        self._log("Sistema pronto.")

    # ------------------------------------------------------------------
    # Montagem das Abas Especiais (Itens e Configurações)
    # ------------------------------------------------------------------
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

    # ------------------------------------------------------------------
    # Auxiliares de Log e UI
    # ------------------------------------------------------------------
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

    def _on_change_modalidade(self, choice):
        if choice.startswith("9"):
            self.entry_cotacao.delete(0, "end")
            self.entry_cotacao.configure(state="disabled")
        else:
            self.entry_cotacao.configure(state="normal")

    def _on_change_transportadora(self, choice):
        self._calcular_faturamento()

    @property
    def pedido_atual(self) -> PreNota:
        if self.lista_numeros and 0 <= self.indice_atual < len(self.lista_numeros):
            num = self.lista_numeros[self.indice_atual]
            return self.pedidos_carregados.get(num)
        return None

    # ------------------------------------------------------------------
    # Carregamento de Pedidos
    # ------------------------------------------------------------------
    def _carregar_pedidos_async(self):
        texto_input = self.entry_numero_pedido.get().strip()
        if not texto_input:
            self._log("⚠️ Digite ao menos um número de pedido.")
            return

        numeros = [n.strip() for n in texto_input.split(",") if n.strip()]
        forcar_redownload = self.chk_redownload_var.get()

        self.btn_buscar.configure(state="disabled")
        self._iniciar_progresso()
        self._log(
            f"Iniciando processamento para {len(numeros)} pedido(s)..."
        )

        threading.Thread(
            target=self._worker_carregar_pedidos,
            args=(numeros, forcar_redownload),
            daemon=True,
        ).start()

    def _worker_carregar_pedidos(self, numeros, forcar_redownload):
        novos_pedidos = {}
        numeros_sucesso = []

        for num in numeros:
            try:
                path_html = Path("pedidos") / f"{num}.html"

                if forcar_redownload or not path_html.exists():
                    self._log(f"Baixando HTML do Mercus para pedido {num}...")
                    sucesso = PreNota.baixar_html_mercus(num)
                    if not sucesso:
                        self._log(f"❌ Falha ao obter HTML do pedido {num}.")
                        continue

                self._log(f"Processando pedido {num}...")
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

                self._log(f"Mapeando códigos Omie do pedido {num}...")
                pedido.mapear_codigos_locais()

                novos_pedidos[num] = pedido
                numeros_sucesso.append(num)
                self.status_pedidos[num] = "⏳"
                self._log(f"✅ Pedido {num} pronto!")

            except Exception as e:
                self._log(f"❌ Erro ao processar pedido {num}: {e}")

        if numeros_sucesso:
            self.pedidos_carregados = novos_pedidos
            self.lista_numeros = numeros_sucesso
            self.indice_atual = 0

            self.after(0, self._atualizar_controles_navegacao)
            self.after(0, self._exibir_pedido_selecionado)
        else:
            self._log("⚠️ Nenhum pedido pôde ser carregado.")

        self._parar_progresso()
        self.btn_buscar.configure(state="normal")

    # ------------------------------------------------------------------
    # Navegação entre Pedidos
    # ------------------------------------------------------------------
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

        pct_padrao = p.porcentagem if getattr(p, "porcentagem", None) else "20"
        self.entry_pct.delete(0, "end")
        self.entry_pct.insert(0, pct_padrao)

        cond_atual = getattr(p, "condicao_pagamento", "")
        self.entry_cond_pgmt.delete(0, "end")
        self.entry_cond_pgmt.configure(
            placeholder_text=f"Atual: {cond_atual}" if cond_atual else "Manter atual"
        )

        transp_pedido = getattr(p, "transportadora", "")
        if transp_pedido in self.dict_transportadoras:
            self.combo_transportadora.set(transp_pedido)
        elif transp_pedido and transp_pedido not in ["False", "Sem Transportadora"]:
            self.combo_transportadora.set(transp_pedido)
        else:
            self.combo_transportadora.set("--------")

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

    # ------------------------------------------------------------------
    # Cálculos e Envio
    # ------------------------------------------------------------------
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
        cot_in = self.entry_cotacao.get().strip().replace(",", ".") or "0"
        vol_in = self.entry_volumes.get().strip() or "1"
        peso_in = self.entry_peso.get().strip().replace(",", ".") or "0"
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

        p.calcular_ajustes_faturamento(
            pct_input=pct_in,
            cond_pgmt_input=cond_pgmt_in,
            mod_frete=mod_sel,
            volumes=vol_in,
            valor_cotacao=float(cot_in),
            peso_bruto=float(peso_in),
        )

        frete_tabelado = (
            float(p.frete_tabelado)
            if getattr(p, "frete_tabelado", None) is not None
            else 0.0
        )
        valor_cotacao = (
            float(p.valor_cotacao)
            if getattr(p, "valor_cotacao", None) is not None
            else 0.0
        )
        frete_nota = (
            float(p.frete_nota)
            if getattr(p, "frete_nota", None) is not None
            else 0.0
        )
        valor_pedido = (
            float(p.valor_pedido)
            if getattr(p, "valor_pedido", None) is not None
            else 0.0
        )
        valor_nf = (
            float(p.valor_nf)
            if getattr(p, "valor_nf", None) is not None
            else 0.0
        )
        pct_fat = (
            float(p.pct_faturamento)
            if getattr(p, "pct_faturamento", None) is not None
            else 0.2
        )

        self.lbl_card_pedido.configure(text=f"R$ {valor_pedido:,.2f}")
        self.lbl_card_nf.configure(text=f"R$ {valor_nf:,.2f}")

        mod_map = {"0": "CIF", "1": "FOB", "9": "SEM FRETE"}
        mod_desc = mod_map.get(str(p.mod_frete), "N/A")

        status_str = self.status_pedidos.get(p.numero, "⏳")

        resumo = (
            f"PEDIDO: {p.numero}  [{status_str}]  ({self.indice_atual + 1}/{len(self.lista_numeros)})\n"
            f"{'=' * 48}\n"
            f"Cliente:        {p.cliente.nome if hasattr(p, 'cliente') and p.cliente else ''}\n"
            f"Vendedor:       {getattr(p, 'vendedor', '')}\n"
            f"Pagamento:      {getattr(p, 'condicao_pagamento', '')}\n"
            f"Transportadora: {p.transportadora}\n"
            f"Tabela:         {getattr(p, 'tabela_mercos', '')}\n"
            f"{'-' * 48}\n"
            f"Modalidade:     {mod_desc}\n"
            f"Volumes:        {p.volumes}\n"
            f"Peso Bruto:     {p.peso_bruto} kg\n"
            f"Frete Tabelado: R$ {frete_tabelado:,.2f}\n"
            f"Valor Cotação:  R$ {valor_cotacao:,.2f}\n"
            f"Frete na Nota:  R$ {frete_nota:,.2f}\n"
            f"{'-' * 48}\n"
            f"Valor Pedido:   R$ {valor_pedido:,.2f}\n"
            f"Valor NF ({pct_fat * 100:.1f}%): R$ {valor_nf:,.2f}\n"
        )

        self._atualizar_resumo_texto(resumo)

    # Envio Único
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
                logging.info(
                    f"SUCESSO | Pedido {pedido.numero} enviado via GUI"
                )
            else:
                self._log(f"❌ Erro ao enviar pré-nota {pedido.numero}.")
        except Exception as e:
            self._log(f"❌ Exceção ao enviar: {e}")
        finally:
            self._parar_progresso()
            self.btn_enviar.configure(state="normal")
            self.btn_enviar_todos.configure(state="normal")

    # Envio em Lote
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
                    logging.info(
                        f"SUCESSO LOTE | Pedido {num} enviado via GUI"
                    )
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

    # ------------------------------------------------------------------
    # Ações da Aba de Configuração e Exportação de Logs
    # ------------------------------------------------------------------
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

            with open(
                "transportadoras.json", "w", encoding="utf-8"
            ) as f:
                json.dump(dict_t, f, indent=4)

            self.dict_transportadoras = dict_t
            self.lista_transportadoras = ["--------"] + list(dict_t.keys())
            self.combo_transportadora.configure(values=self.lista_transportadoras)

            self.entry_add_transp_nome.delete(0, "end")
            self.entry_add_transp_cod.delete(0, "end")
            self._log(
                f"✅ Transportadora {nome} adicionada em transportadoras.json!"
            )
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
                json.dump(subs, f, indent=4)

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
            with open(
                caminho_salvar, "w", newline="", encoding="utf-8-sig"
            ) as f_csv:
                writer = csv.writer(f_csv, delimiter=";")
                writer.writerow(
                    [
                        "Pedido",
                        "Cliente",
                        "Vendedor",
                        "Transportadora",
                        "Modalidade",
                        "Valor Pedido",
                        "Valor NF",
                        "Status Envio",
                    ]
                )

                for num in self.lista_numeros:
                    p = self.pedidos_carregados.get(num)
                    if p:
                        writer.writerow(
                            [
                                p.numero,
                                getattr(p.cliente, "nome", "")
                                if hasattr(p, "cliente")
                                else "",
                                getattr(p, "vendedor", ""),
                                getattr(p, "transportadora", ""),
                                getattr(p, "mod_frete", ""),
                                getattr(p, "valor_pedido", 0.0),
                                getattr(p, "valor_nf", 0.0),
                                self.status_pedidos.get(num, "Pendente"),
                            ]
                        )

            self._log(f"📊 Histórico exportado com sucesso para: {caminho_salvar}")
        except Exception as e:
            self._log(f"❌ Erro ao exportar histórico: {e}")


if __name__ == "__main__":
    app = SistemaPreNotasApp()
    app.mainloop()