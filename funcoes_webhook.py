import pyautogui
import xml.etree.ElementTree as ET
import requests
import os
import time
import queue
import subprocess
import traceback
from decimal import Decimal


from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from notion import login_mercus, seta_nf, id_pedido_notion, atualiza_dados_faturamento, equipe, atualiza_rastreio, date_parser, cnpj_remetente, usuario, senha
from dependencias import selenium_esta_rodando

fila_tarefas = queue.Queue()
fila_braspress = queue.Queue()

def enviar_mensagem(ip, usuario, senha, mensagem):
    comando = [
        "psexec",
        f"\\\\{ip}",
        "-accepteula",  # Evita travar pedindo aceitação de licença
        "-u", usuario,
        "-p", senha,
        "-s",
        "msg",
        "*",
        mensagem
    ]
    
    # Executa o comando ocultando a janela preta extra
    resultado = subprocess.run(
        comando,
        capture_output=True,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW
    )
    
    if resultado.returncode == 0:
        print(f"[OK] Mensagem enviada para {ip}")
    else:
        print(f"[ERRO] Falha ao enviar para {ip}: {resultado.stderr}")

def dados_atualizados_pedido(driver):
    qtd_itens = driver.find_element(By.XPATH, '//*[@id="rodape_itens_pedido_js"]/div[1]/div[1]/div[2]/strong').text.replace('.','')
    qtd_total = driver.find_element(By.XPATH, '//*[@id="rodape_itens_pedido_js"]/div[1]/div[2]/div[2]/strong').text.replace('.','')
    valor_pedido = driver.find_element(By.CLASS_NAME, 'rodape-valor-total').text
    transportadora = driver.find_element(By.XPATH, '//*[@id="informacoes_complementares"]/div/div/div[3]/div[2]/div/div[2]').text
    link_mercos = driver.current_url
    pagamento_mercos = driver.find_element(By.XPATH, '//*[@id="informacoes_complementares"]/div/div/div[2]/div[1]/div/div[2]').text
    if "A Vista" in pagamento_mercos:
        pagamento = "A VISTA"
    elif "Parcela" in pagamento_mercos:
        pagamento = "CARTÃO"
    else:
        pagamento = "BOLETO"

    vendedor = driver.find_element(By.XPATH, '//*[@id="informacoes_complementares"]/div/div/div[1]/div[4]/div/div[2]').text
    try:
        cot_braspress = float(driver.find_element(By.XPATH, '//*[@id="informacoes_complementares"]/div/div/div[2]/div[3]/div/div[2]').text.replace('.','').replace(',','.'))
    except:
        cot_braspress = 0
    time = equipe(vendedor)
    valor_separado = valor_pedido.split()[1].replace('.','').replace(',','.')
    decimal = Decimal(valor_separado)
    valor_ajustado = float(decimal)
    excursao = False
    if ":" in transportadora:
        excursao = transportadora
        t = transportadora.split(":")[0]
        transportadora = t
    return (qtd_itens, qtd_total, valor_ajustado, link_mercos, vendedor, time, transportadora, excursao, cot_braspress, pagamento, pagamento_mercos)

def download_danfe(danfe_url, numero_nf, pedido):
    url = danfe_url

    output_filename = f"nota_fiscal_saida_{numero_nf}_pedido_{pedido}.pdf" #nota_fiscal_saida_{numero_nf}_pedido_{pedido}.pdf
    output_dir = "C:\\Users\\Lomil Etiquetas\\Desktop\\NFS"
    file_path = os.path.join(output_dir, output_filename)
    # 1. Send an HTTP GET request to the URL
    response = requests.get(url, allow_redirects=True)

    # 2. Check if the request was successful
    if response.status_code == 200:
        # 3. Open a local file in 'wb' (write binary) mode and save the content
        with open(file_path, "wb") as pdf_file:
            pdf_file.write(response.content)
        print("Download complete!")
    else:
        print(f"Failed to download. Status code: {response.status_code}")
    return file_path

def download_xml(xml_url, numero_nf, pedido):
    url = xml_url

    output_filename = f"xml_{numero_nf}_pedido_{pedido}.xml"
    output_dir = "C:\\Users\\Lomil Etiquetas\\Desktop/XML"
    file_path = os.path.join(output_dir, output_filename)
    # 1. Send an HTTP GET request to the URL
    response = requests.get(url, allow_redirects=True)

    # 2. Check if the request was successful
    if response.status_code == 200:
        # 3. Open a local file in 'wb' (write binary) mode and save the content
        with open(file_path, "wb") as xml_file:
            xml_file.write(response.content)
        print("Download complete!")
    else:
        print(f"Failed to download. Status code: {response.status_code}")

def pega_pedido_xml(url_xml):
    # url_xml = 'https://cdn.omie.com.br/repository/897035c99c49512b4b40dbcb0d23ed10/d9ece551c0ccca3a1b7ec200e5cdc2bd/23260731161476000138550010000121441651542055-procNFe.xml?response-content-type=application%2Foctet-stream&AWSAccessKeyId=AKIA4INFFOTW64RNC5N7&Expires=1784817399&Signature=mdNP%2Fr1uFTnXfTBWRIr6l%2Fgpfco%3D'

    xml = requests.get(url_xml).text
    # 1. Parse the XML file
    root = ET.fromstring(xml)
    # root = tree.getroot()
    info = root[0][0]
    ide = info.find("{http://www.portalfiscal.inf.br/nfe}ide")
    nat_op = ide.find("{http://www.portalfiscal.inf.br/nfe}natOp").text
    if nat_op == "Remessa em Bonificacao, Doacao ou Brinde":
        return nat_op
    else:
        compra = info.find("{http://www.portalfiscal.inf.br/nfe}compra")
        pedido_nf = compra.find("{http://www.portalfiscal.inf.br/nfe}xPed").text
        transp = info.find("{http://www.portalfiscal.inf.br/nfe}transp")
        mod_frete = transp.find("{http://www.portalfiscal.inf.br/nfe}modFrete").text
        vol = transp.find("{http://www.portalfiscal.inf.br/nfe}vol")
        volumes = vol.find("{http://www.portalfiscal.inf.br/nfe}qVol").text
        return (pedido_nf, mod_frete, volumes)

def upload_danfe(dados):
    numero_nf = dados['event']['numero_nf']
    xml = dados['event']['nfe_xml']
    info_pedido = pega_pedido_xml(xml)
    if type(info_pedido) == str:
        return
    pedido = info_pedido[0]
    volumes = info_pedido[2]
    output_filename = f"nota_fiscal_saida_{numero_nf}_pedido_{pedido}.pdf"
    output_dir = "C:\\Users\\Lomil Etiquetas\\Desktop\\NFS"
    file = os.path.join(output_dir, output_filename)

    chrome_options = Options()
    
    # Add the experimental "detach" option
    chrome_options.add_experimental_option("detach", True)
    chrome_options.add_argument("--headless=new")
    # chrome_options.add_argument("--window-size=1920,1080")
    with webdriver.Chrome(options=chrome_options) as driver:
    
        driver.get("https://app.mercos.com/384882/pedidos/")
        login_mercus(driver)

        # Pesquisa o pedido
        try:
            caixa = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, '//*[@id="id_texto"]'))
            )
            caixa.send_keys(pedido, Keys.ENTER)
            print(f"Pesquisando pedido {pedido}")
        except Exception as e:
            print("Não foi possivel localizar o pedido", e)


        try:
            pagina_pedido = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.CLASS_NAME, 'numero-pedido'))
            )
            pagina_pedido.click()
            print(f"Pagina do pedido {pedido} clicada")
        except Exception as e:
            print(f"Pagina do pedido não pode ser clicada", e)

        # 1. Caminho absoluto do arquivo
        file_path = os.path.abspath(file)
        try:
            btn_drop = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, '//*[@id="outras_opcoes"]/a'))
            )
            driver.execute_script("arguments[0].scrollIntoView(true);", btn_drop)
            # time.sleep(0.5)
            # driver.execute_script("arguments[0].click();", btn_drop)
            btn_drop.click()
            print("Botão drop localizado e clicado")
        except Exception as e:
            print("Não foi possivel localizar ou clicar no botão drop", e)

        try:
            btn_anexar = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.ID, "btn_anexar"))
            )
            btn_anexar.click()
            # driver.execute_script("arguments[0].click();", btn_anexar)
            print("Botão anexar localizado e clicado")
        except Exception as e:
            print("Botão anexar nao localizado ou não clicado", e)

        try:
            # 3. CORREÇÃO: Busca por By.ID para bater com o id criado no JavaScript
            file_input = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.NAME, "arquivo"))
            )
            print("Input localizado")

            # 4. Força o pai (a DIV oculta) a ficar visível para o Selenium não travar
            div_pai = file_input.find_element(By.XPATH, "..")
            driver.execute_script(
                "arguments[0].style.visibility = 'visible'; arguments[0].style.opacity = '1';", 
                div_pai
            )
            print("DIV pai tornada visivel")
        except Exception as e:
            print("Falhou aqui", e)

        try:
            # 5. Envia o arquivo
            file_input.send_keys(file_path)
            time.sleep(3)
            pyautogui.press('escape') 
            # driver.quit()
            print(f"Upload da nf do pedido {pedido} completa")
        except Exception as e:
            print("Excessão do upload", e)

        try:
            dados_atualizados = dados_atualizados_pedido(driver)
            print("Dados atualizados do pedido capturadas", dados_atualizados)
            id_pedido = id_pedido_notion(pedido)[0]
            atualiza_dados_faturamento(id_pedido, dados_atualizados, volumes)
            # driver.quit()
        except Exception as e:
            print("Erro na atualização dos dados do pedido ", e)
        
        try:
            print("Faturando pedido na mercos")
            btn_faturar = '//*[@id="btn-faturar-pedido"]'
            faturar = WebDriverWait(driver, 10).until(EC.element_to_be_clickable((By.XPATH, btn_faturar)))

            # faturar.click()
            driver.execute_script("arguments[0].click();", faturar)

            campo_nf = 'id_nota_fiscal'
            nf = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, campo_nf)))
            nf.send_keys(numero_nf)

            # Verifica se o pedido possui tabela/campo de comissão no modal
            # (Use o inspetor do navegador para confirmar o ID ou seletor exato do input de comissão)
            campos_comissao = driver.find_elements(By.XPATH, '//*[@id="id_parcela_formset-0-valor_parcela_comissao"]')
            
            if campos_comissao and campos_comissao[0].is_displayed():
                print("Pedido com comissão detectado. Aguardando cálculo...")
                WebDriverWait(driver, 10).until(
                    lambda d: campos_comissao[0].get_attribute("value") not in ["", None]
                )
                time.sleep(0.5) # Pequena margem de segurança para o JS finalizar

            # Clica explicitamente no botão roxo "Faturar" em vez de usar Keys.ENTER
            btn_confirmar_faturamento = WebDriverWait(driver, 25).until(
                EC.element_to_be_clickable((By.XPATH, '//*[@id="btn-confirmar-faturamento"]'))
            )
            btn_confirmar_faturamento.click()

            # Aguarda o modal fechar para garantir que salvou
            WebDriverWait(driver, 10).until(EC.invisibility_of_element_located((By.ID, "myModalLabel")))
            print(f"Pedido {pedido} faturado com sucesso!")
            
        except Exception:
            print(f"Não foi possível faturar o Pedido {pedido} no Mercos: ")
            traceback.print_exc()
        finally:
            driver.quit()

def imprime_nf(file):
    os.startfile(file, "print")

def trabalhador_fila(fila_tarefas=fila_tarefas):
    while True:
        # Fica bloqueado aqui até que surja algo na fila
        dados = fila_tarefas.get()
        
        try:            
            # Executa o upload (se precisar ser sequencial também)
            while selenium_esta_rodando():
                for i in range(4):
                    pontos = "." * i
                    time.sleep(0.2)
                    print(f"\rAguardando vez para acessar a pagina{pontos:<3}", end="", flush=True)
            upload_danfe(dados)

        except Exception as e:
            print(f"Erro ao processar dados: {e}")
        
        finally:
            # Sinaliza que a tarefa atual terminou, liberando para a próxima
            fila_tarefas.task_done()
            
def processar_dados_webhook(dados):
    try:
        danfe = dados['event']['nfe_danfe']
        xml = dados['event']['nfe_xml']
        numero_nf = dados['event']['numero_nf']
        
        info_pedido = pega_pedido_xml(xml)
        if info_pedido == "Remessa em Bonificacao, Doacao ou Brinde":
            file_path = download_danfe(danfe, numero_nf, pedido="bonificação")
            download_xml(xml, numero_nf, pedido="bonificação")
            imprime_nf(file_path)
            return
        pedido = info_pedido[0]
        mod_frete = info_pedido[1]

        file_path = download_danfe(danfe, numero_nf, pedido)
        download_xml(xml, numero_nf, pedido)
        

        id_pedido, transportadora = id_pedido_notion(pedido)
        seta_nf(id_pedido, numero_nf)
        
        print("Caminho: ", file_path)
        print("Modalidade: ", mod_frete)
        print("Transportadora: ", transportadora)
        print("Pedido: ", pedido, " - NF: ", numero_nf)
        
        if mod_frete in ['0', '1']:
            imprime_nf(file_path)
            print(f"Processo de impresssão do pedido {pedido} - NF: {numero_nf}!")
            
        # O upload via Selenium que consome tempo roda isolado aqui
        # upload_danfe(file=file_path, pedido=pedido)
        # print(f"Processamento concluído com sucesso para o pedido {pedido}!")
        
    except Exception as e:
        print(f"Erro ao processar o webhook em segundo plano: {e}")