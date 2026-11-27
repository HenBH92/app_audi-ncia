"""Entrega progresso e resultado de uma thread pelo loop da interface."""
from queue import Empty, SimpleQueue
from threading import Thread


def executar_em_segundo_plano(janela, funcao, ao_concluir, progresso):
    eventos = SimpleQueue()

    def executar():
        try:
            resultado = funcao(lambda *dados: eventos.put((False, dados)))
        except Exception as erro:
            eventos.put((True, (None, erro)))
        else:
            eventos.put((True, (resultado, None)))

    def receber():
        try:
            while True:
                terminou, dados = eventos.get_nowait()
                if terminou:
                    ao_concluir(*dados)
                    return
                progresso(*dados)
        except Empty:
            janela.after(30, receber)

    thread = Thread(target=executar, daemon=True)
    janela.after(30, receber)
    thread.start()
    return thread
