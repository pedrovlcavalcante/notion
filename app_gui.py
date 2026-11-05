import json
import logging
import os
import ctypes
from pathlib import Path
import threading
import tkinter as tk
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

        myappid = "lomil.prenotas.sistema.2.0"  # Identificador único da tua app
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                myappid
            )
        except Exception:
            pass

        self.title("Sistema de Pré-Notas 2.0")
        self.geometry("1000x850")
        self.minsize(950, 750)

        try:
            self.iconbitmap("icone.ico")  # Caminho para o teu ficheiro .ico
        except Exception as e:
            print(f"Não foi possível carregar o ícone: {e}")

        # Controle de múltiplos pedidos
        self.pedidos_carregados = {}  # {numero: objeto_PreNota}
        self.lista_numeros = []
        self.indice_atual = 0

        # Carrega o dicionário de transportadoras e adiciona a opção sem transportadora
        self.dict_transportadoras = self._carregar_dict_transportadoras()
        self.lista_transportadoras = ["--------"] + list(
            self.dict_transportadoras.keys()
        )

        self._criar_layout()

    def _carregar_dict_transportadoras(self):
        """Carrega os dados das transportadoras do arquivo transportadoras.json."""
        try:
            with open("transportadoras.json", "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Erro ao carregar transportadoras.json: {e}")
            return {}

    def _criar_layout(self):
        # ------------------------------------------------------------------
        # Cabeçalho
        # ------------------------------------------------------------------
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
        self.main_container.pack(fill="both", expand=True, padx=20, pady=10)

        # ------------------------------------------------------------------
        # Lado Esquerdo: Formulário e Entradas
        # ------------------------------------------------------------------
        self.left_frame = ctk.CTkFrame(self.main_container, width=440)
        self.left_frame.pack(side="left", fill="both", padx=(0, 10), pady=0)

        # 1. Busca de Pedidos
        ctk.CTkLabel(
            self.left_frame,
            text="1. Localizar Pedido(s)",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(12, 5))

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

        # Opção de Forçar Redownload
        self.chk_redownload_var = tk.BooleanVar(value=False)
        self.chk_redownload = ctk.CTkCheckBox(
            self.left_frame,
            text="Forçar re-download do HTML (Mercus)",
            variable=self.chk_redownload_var,
            font=ctk.CTkFont(size=12),
        )
        self.chk_redownload.pack(anchor="w", padx=15, pady=(5, 8))

        # Barra de Navegação entre Pedidos
        self.nav_frame = ctk.CTkFrame(self.left_frame)
        self.nav_frame.pack(fill="x", padx=15, pady=(0, 12))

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
        self.combo_pedidos.pack(side="left", fill="x", expand=True, padx=5, pady=5)

        self.btn_proximo = ctk.CTkButton(
            self.nav_frame,
            text="Próximo ►",
            width=80,
            state="disabled",
            command=self._proximo_pedido,
        )
        self.btn_proximo.pack(side="right", padx=5, pady=5)

        # 2. Dados de Faturamento
        ctk.CTkLabel(
            self.left_frame,
            text="2. Parâmetros de Faturamento",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(5, 5))

        # Porcentagem
        self.lbl_pct = ctk.CTkLabel(
            self.left_frame, text="Porcentagem Nota (%):"
        )
        self.lbl_pct.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_pct = ctk.CTkEntry(
            self.left_frame, placeholder_text="Ex: 20"
        )
        self.entry_pct.pack(fill="x", padx=15, pady=(0, 6))

        # Condição de Pagamento (NOVO CAMPO)
        self.lbl_cond_pgmt = ctk.CTkLabel(
            self.left_frame, text="Condição de Pagamento (opcional):"
        )
        self.lbl_cond_pgmt.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_cond_pgmt = ctk.CTkEntry(
            self.left_frame,
            placeholder_text="Deixe em branco para manter a do pedido",
        )
        self.entry_cond_pgmt.pack(fill="x", padx=15, pady=(0, 6))

        # Seleção de Transportadora
        self.lbl_transp = ctk.CTkLabel(
            self.left_frame, text="Transportadora:"
        )
        self.lbl_transp.pack(anchor="w", padx=15, pady=(2, 0))
        self.combo_transportadora = ctk.CTkComboBox(
            self.left_frame,
            values=self.lista_transportadoras,
            command=self._on_change_transportadora,
        )
        self.combo_transportadora.pack(fill="x", padx=15, pady=(0, 6))

        # Modalidade Frete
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
        self.combo_mod_frete.pack(fill="x", padx=15, pady=(0, 6))

        # Cotação de Frete
        self.lbl_cotacao = ctk.CTkLabel(
            self.left_frame, text="Valor da Cotação (R$):"
        )
        self.lbl_cotacao.pack(anchor="w", padx=15, pady=(2, 0))
        self.entry_cotacao = ctk.CTkEntry(
            self.left_frame, placeholder_text="0.00"
        )
        self.entry_cotacao.pack(fill="x", padx=15, pady=(0, 6))

        # Volumes e Peso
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

        # Botão Calcular
        self.btn_calcular = ctk.CTkButton(
            self.left_frame,
            text="Recalcular Pedido Atual",
            fg_color="gray",
            hover_color="#555555",
            command=self._calcular_faturamento,
        )
        self.btn_calcular.pack(fill="x", padx=15, pady=(10, 6))

        # Botão Enviar
        self.btn_enviar = ctk.CTkButton(
            self.left_frame,
            text="🚀 Enviar Pré-Nota Atual",
            fg_color="#1f6aa5",
            hover_color="#144870",
            height=38,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._enviar_omie_notion_async,
        )
        self.btn_enviar.pack(fill="x", padx=15, pady=(0, 12))

        # ------------------------------------------------------------------
        # Lado Direito: Resumo e Console de Logs
        # ------------------------------------------------------------------
        self.right_frame = ctk.CTkFrame(self.main_container)
        self.right_frame.pack(
            side="right", fill="both", expand=True, padx=(10, 0)
        )

        ctk.CTkLabel(
            self.right_frame,
            text="Resumo do Pedido",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(12, 5))

        self.txt_resumo = ctk.CTkTextbox(
            self.right_frame, font=ctk.CTkFont(family="Consolas", size=13)
        )
        self.txt_resumo.pack(fill="both", expand=True, padx=15, pady=(0, 10))
        self.txt_resumo.insert("1.0", "Aguardando carregamento de pedidos...")
        self.txt_resumo.configure(state="disabled")

        ctk.CTkLabel(
            self.right_frame,
            text="Log de Execução",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=15, pady=(5, 2))

        self.txt_log = ctk.CTkTextbox(
            self.right_frame, height=130, font=ctk.CTkFont(family="Consolas", size=11)
        )
        self.txt_log.pack(fill="x", padx=15, pady=(0, 15))
        self._log("Sistema pronto.")

    # ------------------------------------------------------------------
    # Auxiliares de Log e UI
    # ------------------------------------------------------------------
    def _log(self, mensagem):
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"> {mensagem}\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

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
    # Processamento de Múltiplos Pedidos e Worker Thread
    # ------------------------------------------------------------------
    def _carregar_pedidos_async(self):
        texto_input = self.entry_numero_pedido.get().strip()
        if not texto_input:
            self._log("⚠️ Digite ao menos um número de pedido.")
            return

        numeros = [n.strip() for n in texto_input.split(",") if n.strip()]
        forcar_redownload = self.chk_redownload_var.get()

        self.btn_buscar.configure(state="disabled")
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

                # Proteção contra NoneType em valor_pedido e frete_tabelado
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

        self.combo_pedidos.configure(
            values=self.lista_numeros, state="readonly"
        )
        self.combo_pedidos.set(self.lista_numeros[self.indice_atual])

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
        if escolha in self.lista_numeros:
            self.indice_atual = self.lista_numeros.index(escolha)
            self._atualizar_controles_navegacao()
            self._exibir_pedido_selecionado()

    def _exibir_pedido_selecionado(self):
        p = self.pedido_atual
        if not p:
            return

        # Preenche porcentagem
        pct_padrao = p.porcentagem if getattr(p, "porcentagem", None) else "20"
        self.entry_pct.delete(0, "end")
        self.entry_pct.insert(0, pct_padrao)

        # Atualiza a condição de pagamento no campo
        cond_atual = getattr(p, "condicao_pagamento", "")
        self.entry_cond_pgmt.delete(0, "end")
        self.entry_cond_pgmt.configure(
            placeholder_text=f"Atual: {cond_atual}" if cond_atual else "Manter atual"
        )

        # Preenche transportadora selecionada no Combo
        transp_pedido = getattr(p, "transportadora", "")
        if transp_pedido in self.dict_transportadoras:
            self.combo_transportadora.set(transp_pedido)
        elif transp_pedido and transp_pedido not in ["False", "Sem Transportadora"]:
            self.combo_transportadora.set(transp_pedido)
        else:
            self.combo_transportadora.set("--------")

        self._calcular_faturamento()

    # ------------------------------------------------------------------
    # Cálculos e Envio
    # ------------------------------------------------------------------
    def _calcular_faturamento(self):
        p = self.pedido_atual
        if not p:
            return

        # Proteções numéricas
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

        # Atualiza transportadora ou define sem transportadora (--------)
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

        # Aplica faturamento e alteração opcional de condição de pagamento
        p.calcular_ajustes_faturamento(
            pct_input=pct_in,
            cond_pgmt_input=cond_pgmt_in,
            mod_frete=mod_sel,
            volumes=vol_in,
            valor_cotacao=float(cot_in),
            peso_bruto=float(peso_in),
        )

        # Conversores seguros para montagem do resumo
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

        mod_map = {"0": "CIF", "1": "FOB", "9": "SEM FRETE"}
        mod_desc = mod_map.get(str(p.mod_frete), "N/A")

        resumo = (
            f"PEDIDO SELECIONADO: {p.numero} ({self.indice_atual + 1}/{len(self.lista_numeros)})\n"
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
            f"Observação Interna: {p.observacao_interna}\n"
            f"Informações Adicionais: {p.informacoes_adicionais}\n"
        )

        self._atualizar_resumo_texto(resumo)

    def _enviar_omie_notion_async(self):
        if not self.pedido_atual:
            self._log("⚠️ Nenhum pedido selecionado.")
            return

        self.btn_enviar.configure(state="disabled")
        threading.Thread(target=self._worker_enviar, daemon=True).start()

    def _worker_enviar(self):
        p = self.pedido_atual
        try:
            self._log(f"Deletando pré-nota anterior do pedido {p.numero}...")
            p.deletar_prenota_omie()

            self._log(f"Enviando pré-nota {p.numero} para Omie...")
            if p.enviar_prenota_omie():
                self._log(f"Sincronizando pedido {p.numero} com Notion...")
                p.sincronizar_notion()

                self._log(f"✅ PEDIDO {p.numero} ENVIADO COM SUCESSO!")
                logging.info(f"SUCESSO | Pedido {p.numero} enviado via GUI")
            else:
                self._log(f"❌ Erro ao enviar pré-nota {p.numero}.")
        except Exception as e:
            self._log(f"❌ Exceção ao enviar: {e}")
        finally:
            self.btn_enviar.configure(state="normal")


if __name__ == "__main__":
    app = SistemaPreNotasApp()
    app.mainloop()