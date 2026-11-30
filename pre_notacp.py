from datetime import datetime
import json
import os
from pathlib import Path
import time
from bs4 import BeautifulSoup
from dotenv import load_dotenv
import pandas as pd
import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# Dependências e integrações externas
from dependencias import selenium_esta_rodando, Pedido
from notion import atualiza_cotacao, cria_cotacao, login_mercus, procura

load_dotenv("credentials.env")


class PreNota(Pedido):
    """Subclasse de Pedido responsável pela preparação, cálculo de impostos/fretes
    e faturamento do pedido no ERP Omie e sincronização no Notion.
    """

    APP_KEY = os.getenv("APP_KEY")
    APP_SECRET = os.getenv("APP_SECRET")
    COTACAO_ID = os.getenv("COTACAO")
    GRUPO_ZIGG = [
        "ZIGG-ZAGG DISTRIBUIDORA - FILIAL",
        "ZIGG-ZAGG DISTRIBUIDORA",
        "BELA BIJU",
    ]

    def __init__(self, numero, link=None):
        caminho_novo = Path("pedidos") / f"{numero}.html"
        super().__init__(numero, link, file_path=caminho_novo)

        # Guarda a condição de pagamento original e inicializa a customizada
        self.condicao_pagamento_original = self.condicao_pagamento
        self.condicao_pagamento_custom = None

        # Atributos específicos do faturamento / Omie
        self.cnpj_cpf = None
        self.cod_cliente = None
        self.cod_parcela = None
        self.cod_transportadora = None
        self.cfop = None
        self.file_path_prenota = Path("pedidos") / f"{numero}.html"

        # Atributos ajustados de faturamento
        self.pct_faturamento = 0.20
        self.valor_nf = 0.0
        self.mod_frete = "9"  # 0-CIF, 1-FOB, 9-Sem Frete
        self.volumes = 1
        self.valor_cotacao = 0.0
        self.frete_nota = 0.0
        self.peso_bruto = 0.0
        self.codigos_omie_produtos = []
        self.frete_gratis = False

        # Extrai dados adicionais da página
        self._extrai_dados_adicionais_html()

    @classmethod
    def baixar_html_mercus(cls, numero_pedido, file_path=None):
        """Baixa o HTML do pedido via Selenium se ainda não existir localmente."""
        while selenium_esta_rodando():
            time.sleep(1)

        chrome_options = Options()
        chrome_options.add_experimental_option("detach", True)
        chrome_options.add_argument("--headless=new")

        with webdriver.Chrome(options=chrome_options) as driver:
            driver.get("https://app.mercos.com/384882/pedidos/")
            login_mercus(driver)

            try:
                caixa = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, '//*[@id="id_texto"]'))
                )
                caixa.send_keys(numero_pedido, Keys.ENTER)
            except Exception as e:
                print(f"Erro ao pesquisar pedido {numero_pedido}: {e}")
                return False

            try:
                pagina = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.CLASS_NAME, "numero-pedido"))
                )
                pagina.click()
                WebDriverWait(driver, 10).until(
                    lambda d: d.execute_script("return document.readyState") == "complete"
                )

                if not file_path:
                    file_path = Path("pedidos") / f"{numero_pedido}.html"
                else:
                    file_path.parent.mkdir(exist_ok=True)
                with open(file_path, "w", encoding="utf-8") as file:
                    file.write(driver.page_source)
                print(f"Pedido {numero_pedido} baixado com sucesso.")
                
                return True
            except Exception as e:
                print(f"Erro ao salvar HTML do pedido {numero_pedido}: {e}")
                return False
            finally:
                driver.quit()

    def _extrai_dados_adicionais_html(self):
        """Extrai CNPJ/CPF do cliente a partir do HTML salvo."""
        if not self.file_path_prenota.exists():
            return

        with open(self.file_path_prenota, "rb") as file:
            soup = BeautifulSoup(file, "lxml")

        elem_cnpj = soup.select_one(
            "#selecionado_autocomplete_id_codigo_cliente > span > div > div:nth-child(1) > div:nth-child(1) > h5 > small:nth-child(3)"
        )
        if elem_cnpj:
            lista_cnpj = elem_cnpj.get_text(strip=True, separator=" ").split(" ")
            self.cnpj_cpf = lista_cnpj[1] if len(lista_cnpj) > 1 else lista_cnpj[0]

    def mapear_codigos_locais(self, input_callback=None):
        """Busca códigos do Cliente, Parcela, Transportadora e Produtos."""
        # 1. Cliente
        if self.cnpj_cpf:
            try:
                with open("clientes.json", "r", encoding="utf-8") as f:
                    clientes = json.load(f)
            except Exception:
                clientes = {}

            if self.cnpj_cpf in clientes:
                self.cod_cliente = clientes[self.cnpj_cpf]["codigo"]
            else:
                msg = f"No Pedido {self.numero}, o cliente CNPJ/CPF '{self.cnpj_cpf}' não foi encontrado em clientes.json.\nDigite o código do cliente no Omie:"
                print(f"⚠️ [Pedido {self.numero}] Cliente CNPJ/CPF {self.cnpj_cpf} não cadastrado localmente.")
                if input_callback:
                    res = input_callback(f"Código Cliente Omie (Pedido {self.numero})", msg)
                    self.cod_cliente = int(res.strip()) if res and res.strip().isdigit() else None
                else:
                    res = input(f"Pedido {self.numero} - Digite o código do cliente no Omie: ").strip()
                    self.cod_cliente = int(res) if res.isdigit() else None

        # 2. Consultar CFOP no Omie
        if self.cod_cliente:
            self._consultar_cfop_omie()

        # 3. Parcela
        condicao_ativa = self.condicao_pagamento_custom or self.condicao_pagamento
        self.cod_parcela = self._buscar_ou_criar_parcela(condicao_ativa)

        # 4. Transportadora
        try:
            with open("transportadoras.json", "r", encoding="utf-8") as f:
                transportadoras = json.load(f)
        except Exception:
            transportadoras = {}

        if self.transportadora in transportadoras:
            self.cod_transportadora = transportadoras[self.transportadora]["codigo"]
        else:
            self.cod_transportadora = False

        # 5. Mapear Códigos Omie dos Produtos
        self._mapear_produtos_omie(input_callback=input_callback)

    def _buscar_ou_criar_parcela(self, parcela_nome, criar_na_omie=True):
        if not parcela_nome or str(parcela_nome).strip() == "":
            parcela_nome = getattr(self, "condicao_pagamento_original", "")

        if str(parcela_nome).strip().lower() == "pix":
            return "000"

        try:
            with open("parcelas.json", "r", encoding="utf-8") as f:
                parcelas = json.load(f)
        except Exception:
            parcelas = {}

        if parcela_nome in parcelas:
            return parcelas[parcela_nome]["codigo"]

        # Durante a digitação na GUI, não faz chamadas à API da Omie
        if not criar_na_omie:
            return None

        print(f"[Pedido {self.numero}] Parcela '{parcela_nome}' não encontrada em parcelas.json. Cadastrando na Omie...")
        cod_nova = self._incluir_parcela_omie(parcela_nome)
        if cod_nova:
            parcelas[parcela_nome] = {"codigo": cod_nova}
            try:
                with open("parcelas.json", "w", encoding="utf-8") as f:
                    json.dump(parcelas, f, indent=4, ensure_ascii=False)
            except Exception as e:
                print(f"Erro ao atualizar parcelas.json: {e}")
            return cod_nova

        orig = getattr(self, "condicao_pagamento_original", None)
        if orig and orig in parcelas:
            return parcelas[orig]["codigo"]

        return "000"

    def _mapear_produtos_omie(self, input_callback=None):
        if self.produtos is None or self.produtos.empty:
            return

        try:
            with open("substituto.json", "r", encoding="utf-8") as f:
                substitutos = json.load(f)
        except Exception:
            substitutos = {}

        try:
            with open("produtos.json", "r", encoding="utf-8") as f:
                produtos_db = json.load(f)
        except Exception:
            produtos_db = {}

        codigos_mapeados = []
        codigos_faltantes = []

        for codigo in self.produtos["Código"]:
            cod_final = substitutos.get(codigo, codigo)
            if cod_final in produtos_db:
                codigos_mapeados.append(produtos_db[cod_final]["codigo_omie"])
            else:
                codigos_faltantes.append(codigo)

        if codigos_faltantes:
            set_faltantes = set(codigos_faltantes)
            print(f"⚠️ [Pedido {self.numero}] Códigos não encontrados no banco: {list(set_faltantes)}")
            novos_substitutos = {}
            for cod in set_faltantes:
                msg = f"No Pedido {self.numero}, o produto Mercus '{cod}' não foi encontrado.\nDigite o código substituto do Omie:"
                if input_callback:
                    sub = input_callback(f"Código Substituto (Pedido {self.numero})", msg)
                else:
                    sub = input(f"Pedido {self.numero} - Digite o código substituto para '{cod}': ").strip()

                if sub and sub.strip():
                    novos_substitutos[cod] = sub.strip()

            if novos_substitutos:
                substitutos.update(novos_substitutos)
                try:
                    with open("substituto.json", "w", encoding="utf-8") as f:
                        json.dump(substitutos, f, indent=4, ensure_ascii=False)
                except Exception as e:
                    print(f"Erro ao salvar substituto.json: {e}")

                self._mapear_produtos_omie(input_callback=input_callback)
                return

        self.produtos["codigo_omie"] = codigos_mapeados

    def _consultar_cfop_omie(self):
        url = "https://app.omie.com.br/api/v1/geral/clientes/"
        payload = {
            "call": "ConsultarCliente",
            "param": [{"codigo_cliente_omie": self.cod_cliente, "codigo_cliente_integracao": ""}],
            "app_key": self.APP_KEY,
            "app_secret": self.APP_SECRET,
        }

        while True:
            try:
                res = requests.post(url, json=payload, timeout=10)
                res_json = res.json()
                estado = res_json.get("estado")
                self.cfop = "5.405" if estado == "CE" else "6.102"
                break
            except requests.exceptions.RequestException:
                print("Erro de conexão com Omie na consulta de cliente. Repetindo em 60s...")
                time.sleep(60)

    def _incluir_parcela_omie(self, parcela_nome):
        url = "https://app.omie.com.br/api/v1/geral/parcelas/"
        payload = {
            "call": "IncluirParcela",
            "param": [{"cParcela": str(parcela_nome)}],
            "app_key": self.APP_KEY,
            "app_secret": self.APP_SECRET,
        }
        try:
            res = requests.post(url, json=payload, timeout=10).json()
            if res.get("cCodStatus") == "0":
                print("Parcela cadastrada com sucesso!")
                return res.get("cCodParcela")
            print(f"Erro ao cadastrar parcela: {res.get('cDesStatus')}")
        except Exception as e:
            print(f"Exceção ao cadastrar parcela na Omie: {e}")
        return None

    def deletar_prenota_omie(self):
        """Exclui a pré-nota existente na Omie antes de enviar a atualizada."""
        url = "https://app.omie.com.br/api/v1/produtos/pedido/"
        payload = {
            "call": "ExcluirPedido",
            "param": [{"codigo_pedido": 0, "codigo_pedido_integracao": str(self.codigo_integração)}],
            "app_key": self.APP_KEY,
            "app_secret": self.APP_SECRET,
        }
        res = requests.post(url, json=payload).json()
        if "faultstring" in res and "já foi faturado" in res["faultstring"]:
            print("Erro: Pedido já faturado, não é possível excluir a pré-nota.")
            return False
        print("Pré-nota anterior excluída com sucesso (ou inexistente).")
        return True

    def enviar_prenota_omie(self, tentativa=1):
        """Gera o payload e inclui/atualiza a pré-nota de venda na Omie."""
        # Resolve ou cadastra a parcela definitiva na Omie apenas no momento do envio
        self.cod_parcela = self._buscar_ou_criar_parcela(
            self.condicao_pagamento, criar_na_omie=True
        )

        cod_int = self.codigo_integração if tentativa == 1 else f"pedido{self.numero}t{tentativa}"
        
        det = []
        for _, row in self.produtos.iterrows():
            valor_item = max(row["Preço Líq."] * self.pct_faturamento, 0.01)
            det.append({
                "ide": {"codigo_item_integracao": str(row["codigo_omie"])},
                "produto": {
                    "cfop": str(self.cfop),
                    "codigo_produto": str(row["codigo_omie"]),
                    "quantidade": int(row["Qtde."]),
                    "valor_unitario": valor_item,
                },
            })

        payload = {
            "call": "IncluirPedido",
            "param": [{
                "cabecalho": {
                    "codigo_pedido_integracao": cod_int,
                    "codigo_cliente": self.cod_cliente,
                    "data_previsao": datetime.today().strftime("%d/%m/%Y"),
                    "etapa": "50",
                    "codigo_parcela": str(self.cod_parcela),
                    "codigo_cenario_impostos": 9553371106,
                },
                "det": det,
                "frete": {
                    "modalidade": str(self.mod_frete),
                    "quantidade_volumes": self.volumes,
                    "valor_frete": self.frete_nota,
                    "peso_bruto": self.peso_bruto,
                },
                "informacoes_adicionais": {
                    "codigo_categoria": "1.01.03",
                    "codigo_conta_corrente": 9520897830,
                    "numero_pedido_cliente": str(self.numero),
                    "consumidor_final": "S",
                    "enviar_email": "N",
                },
            }],
            "app_key": self.APP_KEY,
            "app_secret": self.APP_SECRET,
        }

        if self.cod_transportadora:
            payload["param"][0]["frete"]["codigo_transportadora"] = self.cod_transportadora

        try:
            res = requests.post("https://app.omie.com.br/api/v1/produtos/pedido/", json=payload, timeout=(5, 10))
            res.raise_for_status()
            print(f"Envio Omie: {res.json().get('descricao_status', 'Sucesso')}")
            return True
        except requests.exceptions.ReadTimeout:
            print("Envio concluído (timeout na resposta do servidor).")
            return True
        except requests.exceptions.RequestException as e:
            print(f"Erro no envio (Tentativa {tentativa}): {e}. Tentando novamente...")
            time.sleep(60)
            return self.enviar_prenota_omie(tentativa=tentativa + 1)

    def _calcular_frete_especial(self):
        cidade = self.cliente.cidade.upper() if getattr(self.cliente, "cidade", None) else ""
        estado = getattr(self.cliente, "estado", "")

        if self.transportadora == "CB EXPRESS":
            return max(0.045 * self.valor_nf, 50.0)
        elif self.transportadora == "EXPRESS FORTALEZA":
            return max(0.045 * self.valor_nf, 33.0)
        elif self.transportadora == "TRANSCEARA":
            if estado == "PI":
                return max(0.10 * self.valor_nf, 115.70) if cidade == "TERESINA" else max(0.12 * self.valor_nf, 130.0)
            elif estado == "MA":
                return max(0.13 * self.valor_nf, 141.0) if cidade in ["SÃO LUIS", "SAO LUIS"] else max(0.15 * self.valor_nf, 163.44)
            elif estado == "PA":
                return max(0.16 * self.valor_nf, 184.62)
            elif estado == "PE":
                return max(0.12 * self.valor_nf, 130.43)
        return 0.0

    def calcular_ajustes_faturamento(self, pct_input="", cond_pgmt_input="", mod_frete="9", volumes=1, valor_cotacao=0.0, peso_bruto=0.0, frete_gratis=False):
        """Aplica percentuais de nota, parcelamento, frete e transportadora."""
        self.frete_gratis = bool(frete_gratis)

        # 1. Definição do Percentual
        if getattr(self.cliente, "nome", "") in self.GRUPO_ZIGG:
            self.pct_faturamento = 0.12
        elif pct_input != "":
            try:
                self.pct_faturamento = float(pct_input) / 100.0
            except ValueError:
                self.pct_faturamento = 0.20
        else:
            try:
                self.pct_faturamento = float(self.porcentagem) / 100.0 if getattr(self, "porcentagem", None) else 0.20
            except ValueError:
                self.pct_faturamento = 0.20

        # 2. Atualização Persistente da Condição de Pagamento e Código da Parcela
        # 2. Atualização da Condição de Pagamento (consulta apenas local em tempo real)
        if cond_pgmt_input and cond_pgmt_input.strip() != "":
            self.condicao_pagamento_custom = cond_pgmt_input.strip()
            self.condicao_pagamento = self.condicao_pagamento_custom
        else:
            self.condicao_pagamento_custom = None
            self.condicao_pagamento = getattr(self, "condicao_pagamento_original", self.condicao_pagamento)

        self.cod_parcela = self._buscar_ou_criar_parcela(
            self.condicao_pagamento, criar_na_omie=False
        )

        self.valor_nf = self.valor_pedido * self.pct_faturamento
        self.mod_frete = str(mod_frete)
        self.volumes = int(volumes)
        self.peso_bruto = float(peso_bruto)

        # 3. Regras de Frete Especiais por Transportadora
        if self.transportadora in ["CB EXPRESS", "EXPRESS FORTALEZA", "TRANSCEARA"]:
            valor_cotacao = self._calcular_frete_especial()

        self.valor_cotacao = float(valor_cotacao)

        # 4. Determinação do Frete na NF (Considera se Frete Grátis está marcado)
        if self.mod_frete in ["9", 9]:
            self.cod_transportadora = False
            self.valor_cotacao = 0.0
            self.frete_nota = 0.0
        elif self.frete_gratis:
            self.frete_nota = 0.0
        elif self.pct_faturamento == 1.0:
            self.frete_nota = self.valor_cotacao
        else:
            self.frete_nota = self.valor_cotacao if (self.valor_cotacao < self.frete_tabelado or self.valor_pedido < 2000) else self.frete_tabelado

        if self.mod_frete == "0" and self.transportadora == "P/ SÃO PAULO":
            self.cod_transportadora = 10075477230

    def sincronizar_notion(self):
        """Procura ou cria a cotação no Notion e atualiza com os valores calculados."""
        res_cotacao = procura(self.numero, titulo="COTACAO", source=self.COTACAO_ID)
        try:
            id_cotacao = res_cotacao.json()["results"][0]["id"]
        except Exception:
            print(f"Cotação do pedido {self.numero} não encontrada no Notion. Criando...")
            try:
                res_pedido = procura(self.numero)
                id_pedido = res_pedido.json()["results"][0]["id"]
                nova_cot = cria_cotacao(self.numero, id_pedido, self.frete_tabelado)
                id_cotacao = nova_cot.json()["id"]
            except Exception as e:
                print(f"Erro ao vincular pedido no Notion: {e}")
                return False

        if getattr(self, "ct_braspress", 0.0) == 0.0 and self.transportadora == 'BRASPRESS':
            self.ct_braspress = self.valor_cotacao

        atualiza_cotacao(
            id=id_cotacao,
            valor_cotacao=self.valor_cotacao,
            pre_nota=True,
            nota_cheia=(self.pct_faturamento == 1.0),
            ct_braspress=getattr(self, "ct_braspress", 0.0)
        )
        return True

    def exibir_painel_informativo(self):
        """Exibe o painel formatado no console."""
        mod_map = {"0": "CIF", "1": "FOB", "9": "SEM FRETE"}
        mod_desc = mod_map.get(str(self.mod_frete), "N/A")

        print("=" * 50)
        print(f"{f'INFORMAÇÕES AJUSTADAS PEDIDO: {self.numero}':^50}")
        print("=" * 50)
        print(f" {'Cliente:':<18} {getattr(self.cliente, 'nome', 'N/A')}")
        print(f" {'Cidade/UF:':<18} {getattr(self.cliente, 'cidade', '')} - {getattr(self.cliente, 'estado', '')}")
        print(f" {'Vendedor:':<18} {self.vendedor} (Equipe: {getattr(self, 'time', '')})")
        print(f" {'Pagamento:':<18} {self.condicao_pagamento}")
        print(f" {'Transportadora:':<18} {self.transportadora}")
        print(f" {'Tabela:':<18} {self.tabela_mercos}")
        print("-" * 50)
        print(f" {'Modalidade Frete:':<18} {mod_desc}")
        print(f" {'Volumes:':<18} {self.volumes}")
        print(f" {'Frete Tabelado:':<18} R$ {self.frete_tabelado:,.2f}")
        print(f" {'Cotação:':<18} R$ {self.valor_cotacao:,.2f}")
        print(f" {'Frete NOTA:':<18} R$ {self.frete_nota:,.2f}")
        print(f" {'Valor Pedido:':<18} R$ {self.valor_pedido:,.2f}")
        print(f" {'Valor NF:':<18} R$ {self.valor_nf:,.2f}")
        print(f" {'Porcentagem:':<18} {self.pct_faturamento * 100:.1f}%")
        print("=" * 50)