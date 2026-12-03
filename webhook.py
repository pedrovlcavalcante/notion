from flask import Flask, request, jsonify
import threading
from funcoes_webhook import *
import tkinter as tk
from tkinter import messagebox

app = Flask(__name__)

monitor = threading.Thread(target=trabalhador_fila, daemon=True, name="Monitor")
monitor.start()

@app.route('/', methods=['POST'])
def receber_webhook():
    dados = request.json
    print("Webhook recebido no terminal. Respondendo ao servidor externo...")

    fila_tarefas.put(dados)

    # Dispara a função pesada em uma linha de execução paralela (Thread)
    thread_impressão = threading.Thread(target=processar_dados_webhook, args=(dados,), name="Impressão")
    thread_impressão.start()

    # Retorna IMEDIATAMENTE o status 200. O servidor externo para de reenviar!
    return jsonify({"status": "sucesso", "mensagem": "Webhook recebido e em processamento!"}), 200

@app.route('/webhook', methods=['POST'])
def receber_webhook_notion():
    dados = request.json
    propriedades = dados['data']['properties']
    pedido = propriedades['Nome']['title'][0]['text']['content']
    progresso = propriedades['PROGRESSO']['status']['name']
    msg = f"Pedido {pedido} foi pago"
    if progresso == 'PENDENTE FINANCEIRO':
        enviar_mensagem("DESKTOP-06INP66", "PRINTER", "PRINTER", msg)
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', 1)
    # print(dados)
        messagebox.showinfo("Notion", msg, parent=root)
        root.destroy()

    # Retorna IMEDIATAMENTE o status 200. O servidor externo para de reenviar!
    return jsonify({"status": "sucesso", "mensagem": "Webhook recebido e em processamento!"}), 200

@app.route('/braspress', methods=['POST'])
def braspress():
    dados = request.json
    fila_braspress.put(dados)
    propriedades = dados['data']['properties']
    # print(dados)
    return jsonify({"status": "sucesso", "mensagem": "Webhook recebido e em processamento!"}), 200
if __name__ == '__main__':
    # Roda o servidor localmente na porta 5000
    app.run(port=5000, debug=True, use_reloader=False)
    