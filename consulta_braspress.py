from notion import braspress_em_viagem, rastreamento

def loop_resultados(resultados):
    for resultado in resultados:
        nf = resultado['properties']['NF']['rich_text'][0]['text']['content']
        id_pagina = resultado['id']
        # print("NF: ", )
        # print("ID: ", )
        rastreamento(nf, id_pagina)

def consulta_completa():
    has_more = True
    next_cursor = False

    while has_more:
        consulta = braspress_em_viagem(start=next_cursor)
        resultados = consulta.json()['results']
        has_more = consulta.json()['has_more']
        next_cursor = consulta.json()['next_cursor']
        loop_resultados(resultados)
    
consulta_completa()