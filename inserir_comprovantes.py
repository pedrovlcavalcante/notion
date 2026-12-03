from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from notion import ssw, consulta_completa, insere_comprovante, cnpj_remetente, ssw_psswd

pesquisas = consulta_completa(ssw, False)

nfs = [x[0] for x in pesquisas]
ids_paginas = [x[1] for x in pesquisas]
dicionario = dict(pesquisas)

# print(nfs)
loops = (len(nfs) // 50) + 1

cnpj = cnpj_remetente
senha = ssw_psswd

url = "https://ssw.inf.br/2/rastreamento?"

chrome_options = Options()

# Add the experimental "detach" option
chrome_options.add_experimental_option("detach", True)
chrome_options.add_argument("--headless=new")
chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

driver = webdriver.Chrome(options=chrome_options)
wait = WebDriverWait(driver, 3)
j = 0
for i in range(loops):
    inicio = j
    falta = len(nfs) - j
    if falta > 51:
        fim = j + 51
    else:
        fim = j + falta
    print("Inicio ", inicio)
    print("Fim ", fim)

    driver.get(url)

    # cnpj_input = driver.find_element(By.XPATH, '//*[@id="cnpj"]')
    cnpj_input = wait.until(EC.presence_of_element_located((By.XPATH, '//*[@id="cnpj"]')))
    nf_input = driver.find_element(By.XPATH, '//*[@id="NR"]')
    senha_input = driver.find_element(By.XPATH, '//*[@id="chave"]')
    btn_rastrear = driver.find_element(By.XPATH, '//*[@id="btn_rastrear"]')

    cnpj_input.send_keys(cnpj)

    for j in range(inicio, fim):
        nf_input.send_keys(f"{nfs[j]}\n")
    senha_input.send_keys(senha)

    btn_rastrear.click()

    WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.XPATH, '/html/body/div[5]/main/div[2]/div[1]/table[1]')))
    
    tabela = driver.find_element(By.XPATH, '/html/body/div[5]/main/div[2]/div[1]/table[1]')

    for row in tabela.find_elements(By.TAG_NAME, "tr"):
        try:
            detalhes = row.find_elements(By.TAG_NAME, 'a')
        except:
            continue
        try:
            detalhes[0].click()
        except:
            continue
        try:
            original_window_handle = driver.current_window_handle
            wait.until(EC.number_of_windows_to_be(2))
            new_window_handle = (set(driver.window_handles) - {original_window_handle}).pop()
            driver.switch_to.window(new_window_handle)
            assert driver.current_window_handle == new_window_handle
            comprovante = wait.until(EC.presence_of_element_located((By.XPATH, '//*[@id="base"]/div[3]/div[2]/a[normalize-space()="Comprovante"]')))
            nota_fiscal = wait.until(EC.presence_of_element_located((By.XPATH, '//*[@id="base"]/div[3]/div[1]/div/span[2]'))).text.split()[1].removeprefix("0")
            # dacte = wait.until(EC.presence_of_element_located((By.XPATH, '//*[@id="base"]/div[3]/div[2]/a[normalize-space()="DACTE"]')))
            id_pagina = dicionario.get(nota_fiscal)
            link = comprovante.get_attribute("href")
            if link:
                print(f"Inserindo comprovante nf {nota_fiscal}")
                print(link)
                print(id_pagina)
                x = insere_comprovante(id_pagina, link)
                # print(x.json())
            # print(nota_fiscal, link)
        except:
            continue
        finally:
            driver.close()
            driver.switch_to.window(original_window_handle)
        # div_base = wait.until(EC.presence_of_element_located((By.XPATH, '//*[@id="base"]/div[3]/div[2]')))
        # for campo in div_base.
driver.quit()

    # print(tabela.text)
