"""python -m mangue_app [nuvem]: abre o servidor local (so 127.0.0.1) numa porta livre e o navegador padrao."""
import argparse
import sys
import threading
import webbrowser
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m mangue_app", description="MangueTLS: servidor local e interface no navegador.")
    ap.add_argument("nuvem", nargs="?", help="nuvem (E57, LAS, LAZ, XYZ...) para abrir ao iniciar")
    ap.add_argument("--porta", type=int, default=None, help="porta preferida (padrao 8765; se estiver ocupada, usa outra livre; 0 = qualquer)")
    ap.add_argument("--projetos", help="pasta onde ficam os projetos (padrao: ~/MangueTLS_projetos)")
    ap.add_argument("--sem-navegador", action="store_true", help="nao abre o navegador (testes)")
    a = ap.parse_args(argv)

    import uvicorn
    from .servidor import criar_app, escolher_porta, HOST, PORTA_PADRAO

    nuvem = str(Path(a.nuvem).expanduser().resolve()) if a.nuvem else None
    app = criar_app(a.projetos, nuvem)
    sock = escolher_porta(PORTA_PADRAO if a.porta is None else a.porta)
    porta = sock.getsockname()[1]
    from tls_mangue import __version__
    url = f"http://{HOST}:{porta}/tela/{__version__}/"  # a tela mora sob a versao: nunca usa modulos guardados de outra versao
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=porta, log_level="warning"))

    def abre_navegador():
        while not server.started and not server.should_exit:
            server.config  # espera o servidor subir
            threading.Event().wait(0.1)
        if server.started and not a.sem_navegador:
            webbrowser.open(url)

    print(f"MangueTLS em {url}  (so neste computador; Ctrl+C para encerrar)", flush=True)
    threading.Thread(target=abre_navegador, daemon=True).start()
    try:
        server.run(sockets=[sock])
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
