"""Ponto de entrada do executavel empacotado (PyInstaller).

No executavel, sys.executable e o proprio MangueTLS(.exe), e nao um interpretador Python. O servidor le a nuvem
num subprocesso com `sys.executable -m mangue_app.leitor ENTRADA SAIDA VOXEL [--camadas ...]`; aqui esse caso e atendido
chamando leitor.main (os mesmos argumentos, camadas e codigo de saida). Sem isso, os argumentos caiam no main do app ("unrecognized arguments: -m ...")."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) >= 3 and sys.argv[1] == "-m":
        if sys.argv[2] != "mangue_app.leitor":
            sys.exit(f"modulo nao suportado no executavel: {sys.argv[2]}")
        from mangue_app import leitor
        sys.exit(leitor.main(sys.argv[3:]))
    from mangue_app.__main__ import main
    sys.exit(main())
